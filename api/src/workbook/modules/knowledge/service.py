from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from workbook.core.config import get_settings
from workbook.core.errors import Conflict, NotFound, PayloadTooLarge, ValidationFailed
from workbook.infrastructure.extractors import ExtractionError, check_content, extension_of
from workbook.infrastructure.queue import enqueue
from workbook.infrastructure.storage import get_storage
from workbook.modules.audit.service import Actor, AuditService
from workbook.modules.knowledge.models import Document, KnowledgeBase
from workbook.modules.knowledge.retrieval import RetrievalOptions, retrieve, rewrite_query
from workbook.modules.knowledge.schemas import Citation, DocumentOut, KnowledgeOut, SearchIn, SearchOut
from workbook.modules.providers.models import AIModel
from workbook.modules.providers.service import ProviderService, ResolvedModel, resolve

INGEST_JOB = "knowledge.ingest_document"


@dataclass
class UploadedFile:
    filename: str
    data: bytes


def _safe_filename(name: str) -> str:
    name = name.replace("\\", "/").rsplit("/", 1)[-1].strip().replace("\x00", "")
    return (name or "file")[:255]


class KnowledgeService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.audit = AuditService(session)

    # ---------- knowledge bases ----------

    async def list(self) -> list[KnowledgeOut]:
        stats = (
            select(
                Document.knowledge_base_id,
                func.count().label("docs"),
                func.coalesce(func.sum(Document.chunk_count), 0).label("chunks"),
            )
            .group_by(Document.knowledge_base_id)
            .subquery()
        )
        rows = await self.session.execute(
            select(KnowledgeBase, func.coalesce(stats.c.docs, 0), func.coalesce(stats.c.chunks, 0))
            .outerjoin(stats, stats.c.knowledge_base_id == KnowledgeBase.id)
            .order_by(KnowledgeBase.created_at.desc())
        )
        return [self._out(kb, docs, chunks) for kb, docs, chunks in rows.unique()]

    async def get(self, kb_id: uuid.UUID) -> KnowledgeBase:
        kb = await self.session.get(KnowledgeBase, kb_id)
        if kb is None:
            raise NotFound("Knowledge base")
        return kb

    async def get_out(self, kb_id: uuid.UUID) -> KnowledgeOut:
        kb = await self.get(kb_id)
        docs, chunks = (
            await self.session.execute(
                select(func.count(), func.coalesce(func.sum(Document.chunk_count), 0)).where(
                    Document.knowledge_base_id == kb.id
                )
            )
        ).one()
        return self._out(kb, docs, chunks)

    async def create(
        self,
        name: str,
        description: str,
        embedding_model_id: uuid.UUID,
        chunk_size: int,
        chunk_overlap: int,
        actor: Actor,
    ) -> KnowledgeOut:
        await ProviderService(self.session).get_model(embedding_model_id, expected_type="embedding")
        kb = KnowledgeBase(
            name=name,
            description=description,
            embedding_model_id=embedding_model_id,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            created_by=actor.user_id,
        )
        self.session.add(kb)
        await self.session.flush()
        self.audit.record(actor, "knowledge.created", target_type="knowledge_base", target_id=kb.id, name=name)
        await self.session.commit()
        await self.session.refresh(kb, ["embedding_model"])
        return self._out(kb, 0, 0)

    async def update(self, kb_id: uuid.UUID, name: str | None, description: str | None) -> KnowledgeOut:
        kb = await self.get(kb_id)
        if name is not None:
            kb.name = name
        if description is not None:
            kb.description = description
        await self.session.commit()
        return await self.get_out(kb.id)

    async def delete(self, kb_id: uuid.UUID, actor: Actor) -> None:
        kb = await self.get(kb_id)
        await self.session.delete(kb)
        self.audit.record(actor, "knowledge.deleted", target_type="knowledge_base", target_id=kb_id, name=kb.name)
        await self.session.commit()
        await get_storage().delete_prefix(f"kb/{kb_id}")

    # ---------- documents ----------

    async def list_documents(self, kb_id: uuid.UUID) -> list[DocumentOut]:
        await self.get(kb_id)
        docs = await self.session.scalars(
            select(Document).where(Document.knowledge_base_id == kb_id).order_by(Document.created_at.desc())
        )
        return [DocumentOut.model_validate(d) for d in docs]

    async def upload(self, kb_id: uuid.UUID, files: list[UploadedFile], actor: Actor) -> list[DocumentOut]:
        kb = await self.get(kb_id)
        if not files:
            raise ValidationFailed("No files uploaded")
        max_bytes = get_settings().max_upload_mb * 1024 * 1024
        storage = get_storage()
        created: list[Document] = []
        written: list[str] = []
        seen: set[str] = set()
        try:
            await self._store_files(kb, files, actor, max_bytes, created, written, seen)
            self.audit.record(
                actor,
                "knowledge.documents_uploaded",
                target_type="knowledge_base",
                target_id=kb.id,
                files=[d.filename for d in created],
            )
            await self.session.commit()
        except BaseException:
            # Nothing was committed: remove the blobs written so far.
            await self.session.rollback()
            for key in written:
                await storage.delete(key)
            raise
        return [DocumentOut.model_validate(d) for d in created]

    async def _store_files(
        self,
        kb: KnowledgeBase,
        files: list[UploadedFile],
        actor: Actor,
        max_bytes: int,
        created: list[Document],
        written: list[str],
        seen: set[str],
    ) -> None:
        storage = get_storage()
        for f in files:
            filename = _safe_filename(f.filename)
            if len(f.data) > max_bytes:
                raise PayloadTooLarge(f"{filename} is larger than {max_bytes // (1024 * 1024)} MB")
            try:
                content_type = check_content(filename, f.data)
            except ExtractionError as exc:
                raise ValidationFailed(str(exc)) from exc
            digest = hashlib.sha256(f.data).hexdigest()
            duplicate = digest in seen or await self.session.scalar(
                select(Document.id).where(Document.knowledge_base_id == kb.id, Document.sha256 == digest)
            )
            if duplicate:
                raise Conflict(f"{filename} is already in this knowledge base")
            seen.add(digest)
            doc_id = uuid.uuid4()
            key = f"kb/{kb.id}/{doc_id}{extension_of(filename)}"
            await storage.write(key, f.data)
            written.append(key)
            doc = Document(
                id=doc_id,
                knowledge_base_id=kb.id,
                filename=filename,
                storage_key=key,
                content_type=content_type,
                size_bytes=len(f.data),
                sha256=digest,
                created_by=actor.user_id,
            )
            self.session.add(doc)
            enqueue(
                self.session, INGEST_JOB, {"document_id": str(doc_id)}, max_attempts=get_settings().job_max_attempts
            )
            created.append(doc)

    async def reindex(self, kb_id: uuid.UUID, doc_id: uuid.UUID) -> DocumentOut:
        doc = await self._doc(kb_id, doc_id)
        doc.status, doc.error = "queued", None
        enqueue(self.session, INGEST_JOB, {"document_id": str(doc.id)}, max_attempts=get_settings().job_max_attempts)
        await self.session.commit()
        return DocumentOut.model_validate(doc)

    async def delete_document(self, kb_id: uuid.UUID, doc_id: uuid.UUID, actor: Actor) -> None:
        doc = await self._doc(kb_id, doc_id)
        key = doc.storage_key
        await self.session.delete(doc)
        self.audit.record(
            actor, "knowledge.document_deleted", target_type="document", target_id=doc_id, filename=doc.filename
        )
        await self.session.commit()
        await get_storage().delete(key)

    async def _doc(self, kb_id: uuid.UUID, doc_id: uuid.UUID) -> Document:
        doc = await self.session.get(Document, doc_id)
        if doc is None or doc.knowledge_base_id != kb_id:
            raise NotFound("Document")
        return doc

    # ---------- retrieval ----------

    async def search(
        self,
        knowledge_bases: list[KnowledgeBase],
        query: str,
        top_k: int,
        *,
        mode: str = "hybrid",
        rerank: ResolvedModel | None = None,
        score_threshold: float | None = None,
        keyword_weight: float | None = None,
    ) -> list[Citation]:
        """Hybrid retrieval across knowledge bases (see `retrieval.py` for the pipeline)."""
        opts = RetrievalOptions(top_k=top_k, mode=mode, rerank=rerank, score_threshold=score_threshold)
        if keyword_weight is not None:
            opts.keyword_weight = keyword_weight
        return await retrieve(self.session, knowledge_bases, query, opts)

    async def search_one(self, kb_id: uuid.UUID, body: SearchIn) -> SearchOut:
        """The knowledge base search endpoint: same pipeline the agents use, with every knob exposed."""
        kb = await self.get(kb_id)
        providers = ProviderService(self.session)
        rerank = None
        if body.rerank_model_id:
            rerank = resolve(await providers.get_model(body.rerank_model_id, expected_type="rerank"))
        query, rewritten = body.query, None
        if body.history:
            chat_model = await self.session.scalar(
                select(AIModel).where(AIModel.type == "chat").order_by(AIModel.created_at).limit(1)
            )
            if chat_model is not None:
                history = [{"role": m.role, "content": m.content} for m in body.history]
                rewritten = await rewrite_query(resolve(chat_model), history, body.query)  # type: ignore[arg-type]
                query = rewritten
        results = await self.search(
            [kb],
            query,
            body.top_k,
            mode=body.mode,
            rerank=rerank,
            score_threshold=body.score_threshold,
            keyword_weight=body.keyword_weight,
        )
        return SearchOut(
            query=body.query, rewritten_query=rewritten, mode=body.mode, reranked=rerank is not None, results=results
        )

    async def reindex_all(self, kb_id: uuid.UUID, actor: Actor) -> int:
        """Queue every document of a knowledge base again (after an indexing upgrade or settings change)."""
        await self.get(kb_id)
        docs = list(await self.session.scalars(select(Document).where(Document.knowledge_base_id == kb_id)))
        attempts = get_settings().job_max_attempts
        for doc in docs:
            doc.status, doc.error = "queued", None
            enqueue(self.session, INGEST_JOB, {"document_id": str(doc.id)}, max_attempts=attempts)
        self.audit.record(
            actor, "knowledge.reindexed", target_type="knowledge_base", target_id=kb_id, documents=len(docs)
        )
        await self.session.commit()
        return len(docs)

    @staticmethod
    def _out(kb: KnowledgeBase, docs: int, chunks: int) -> KnowledgeOut:
        return KnowledgeOut(
            id=kb.id,
            created_at=kb.created_at,
            name=kb.name,
            description=kb.description,
            embedding_model_id=kb.embedding_model_id,
            embedding_model_label=kb.embedding_model.label if kb.embedding_model else None,
            embedding_dimensions=kb.embedding_dimensions,
            chunk_size=kb.chunk_size,
            chunk_overlap=kb.chunk_overlap,
            document_count=int(docs),
            chunk_count=int(chunks),
        )
