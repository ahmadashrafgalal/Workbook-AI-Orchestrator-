"""Background job: extract structure → build sections and children → embed → store one document."""

import asyncio
import logging
import uuid

from sqlalchemy import delete, update

from workbook.core.config import get_settings
from workbook.core.db import get_engine, session_factory
from workbook.infrastructure.extractors import ExtractionError
from workbook.infrastructure.extractors.blocks import extract_blocks
from workbook.infrastructure.llm.base import ProviderError
from workbook.infrastructure.llm.embedding_profiles import profile_for
from workbook.infrastructure.sectioning import build_sections, document_title
from workbook.infrastructure.storage import get_storage
from workbook.modules.knowledge import vector_index
from workbook.modules.knowledge.models import Chunk, Document, KnowledgeBase, Section
from workbook.modules.providers.service import resolve

log = logging.getLogger(__name__)


class PermanentError(Exception):
    """Retrying will not help (bad file, misconfiguration)."""


async def _set_status(doc_id: uuid.UUID, status: str, error: str | None = None, chunk_count: int | None = None) -> None:
    values: dict = {"status": status, "error": error}
    if chunk_count is not None:
        values["chunk_count"] = chunk_count
    async with session_factory()() as session:
        await session.execute(update(Document).where(Document.id == doc_id).values(**values))
        await session.commit()


async def ingest_document(payload: dict) -> None:
    doc_id = uuid.UUID(payload["document_id"])
    settings = get_settings()

    async with session_factory()() as session:
        doc = await session.get(Document, doc_id)
        if doc is None:
            return  # deleted before we got to it
        kb = await session.get(KnowledgeBase, doc.knowledge_base_id)
        if kb is None or kb.embedding_model is None:
            await _set_status(doc_id, "failed", "The knowledge base has no embedding model")
            return
        doc.status, doc.error = "processing", None
        await session.commit()
        filename, storage_key = doc.filename, doc.storage_key
        model = resolve(kb.embedding_model)
        kb_id, chunk_size, overlap, expected_dims = kb.id, kb.chunk_size, kb.chunk_overlap, kb.embedding_dimensions

    try:
        data = await get_storage().read(storage_key)
        blocks = await asyncio.to_thread(extract_blocks, filename, data)
        title = document_title(blocks, filename)
        sections = await asyncio.to_thread(
            build_sections, blocks, doc_title=title, child_size=chunk_size, overlap=overlap
        )
        children = [(si, child) for si, section in enumerate(sections) for child in section.children]
        if not children:
            raise PermanentError("No text could be extracted from this file")

        profile = profile_for(model.name)
        inputs = [profile.document(child.embed_text) for _, child in children]
        vectors: list[list[float]] = []
        for start in range(0, len(inputs), settings.embed_batch_size):
            vectors += await model.client.embed(model.name, inputs[start : start + settings.embed_batch_size])
        dims = len(vectors[0])
        if expected_dims and dims != expected_dims:
            raise PermanentError(
                f"The embedding model now returns {dims}-dimensional vectors, "
                f"but this knowledge base uses {expected_dims}"
            )
    except (ExtractionError, PermanentError) as exc:
        await _set_status(doc_id, "failed", str(exc))
        return
    except FileNotFoundError:
        await _set_status(doc_id, "failed", "The uploaded file is missing from storage")
        return
    except ProviderError as exc:
        # Provider hiccup: mark queued again and let the job queue retry with backoff.
        await _set_status(doc_id, "queued", f"Retrying: {exc}")
        raise

    await vector_index.ensure_hnsw_index(get_engine(), dims)
    async with session_factory()() as session:
        await session.execute(delete(Chunk).where(Chunk.document_id == doc_id))
        await session.execute(delete(Section).where(Section.document_id == doc_id))
        rows = [
            Section(
                id=uuid.uuid4(),
                document_id=doc_id,
                knowledge_base_id=kb_id,
                position=i,
                heading=s.heading,
                content=s.content,
                meta=s.meta,
            )
            for i, s in enumerate(sections)
        ]
        session.add_all(rows)
        await session.flush()
        chunk_meta = [{k: v for k, v in s.meta.items() if k in ("number", "status", "type", "page")} for s in sections]
        session.add_all(
            Chunk(
                document_id=doc_id,
                knowledge_base_id=kb_id,
                section_id=rows[si].id,
                chunk_index=i,
                kind=child.kind,
                content=child.text,
                meta=chunk_meta[si],
                search_text=child.search_text,
                dims=dims,
                embedding=vector,
            )
            for i, ((si, child), vector) in enumerate(zip(children, vectors, strict=True))
        )
        if not expected_dims:
            await session.execute(
                update(KnowledgeBase)
                .where(KnowledgeBase.id == kb_id, KnowledgeBase.embedding_dimensions.is_(None))
                .values(embedding_dimensions=dims)
            )
        await session.execute(
            update(Document).where(Document.id == doc_id).values(status="ready", error=None, chunk_count=len(children))
        )
        await session.commit()
    log.info(
        "Indexed document",
        extra={"document_id": str(doc_id), "sections": len(sections), "chunks": len(children), "dims": dims},
    )


async def on_final_failure(payload: dict, error: str) -> None:
    """Called by the worker when a job has used all its attempts."""
    await _set_status(uuid.UUID(payload["document_id"]), "failed", error[:2000])
