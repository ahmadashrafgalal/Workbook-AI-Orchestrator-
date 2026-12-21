"""Retrieval engine: hybrid search → fusion → optional rerank → section expansion → filtering.

Pipeline for one question:

1. **Candidates** (per embedding model group):
   * semantic: nearest children by cosine similarity (HNSW), with the model's query instruction;
   * keyword: Postgres full-text over normalised text (exact tokens + Arabic/English stems);
   * reference: children whose record number matches "المادة 12" / "article 12" in the question.
2. **Fusion**: every candidate gets its cosine similarity; keyword matches add a bounded bonus
   (`keyword_weight` x normalised text rank) and an explicit article reference a large one. Similarity
   stays the backbone, so a cross-language match is not pushed down by same-language keyword hits,
   while exact codes and names still break ties. (Measured: this beats Reciprocal Rank Fusion here.)
3. **Rerank** (optional): a cross-encoder scores (question, passage) pairs; far more precise than embeddings.
4. **Expansion**: children are swapped for their parent section (deduplicated), so the model reads the
   whole rule/paragraph/table rows, not a fragment. Amended records pull in the record that amends them.
5. **Filtering**: weak matches are dropped (reranker score, or similarity unless keyword/reference evidence).
"""

from __future__ import annotations

import logging
import re
import uuid
from collections import defaultdict
from dataclasses import dataclass, field

from sqlalchemy import bindparam, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from workbook.core.errors import UpstreamError
from workbook.infrastructure.llm.base import ChatMessage, ProviderError
from workbook.infrastructure.llm.embedding_profiles import profile_for
from workbook.infrastructure.textnorm import normalize, query_terms
from workbook.modules.knowledge import vector_index
from workbook.modules.knowledge.models import Chunk, Document, KnowledgeBase, Section
from workbook.modules.knowledge.schemas import Citation
from workbook.modules.providers.service import ResolvedModel, resolve

log = logging.getLogger(__name__)

KEYWORD_WEIGHT = 0.10  # bonus for the best keyword match; similarity differences are usually 0.02 to 0.2
REFERENCE_BONUS = 1.0  # an explicit "article 12" always ranks first
# Automatic thresholds (used when an agent does not set one). Calibrated on the evaluation set.
AUTO_MIN_SIMILARITY = 0.30
AUTO_MIN_RERANK = 0.02
STRONG_KEYWORD_RANK = 3  # a top-3 keyword hit is kept even with low similarity
SECTION_MAX_CHARS = 3000

_REFERENCE = re.compile(
    r"(?:الماده|ماده|البند|بند|القاعده|قاعده|article|art\.?|clause|rule|section|§)\s*"
    r"(?:رقم|no\.?|number|#)?\s*[(\[]?\s*(\d{1,4})\b",
    re.IGNORECASE,
)


@dataclass
class RetrievalOptions:
    top_k: int = 5
    mode: str = "hybrid"  # hybrid | semantic | keyword
    rerank: ResolvedModel | None = None
    score_threshold: float | None = None  # None → automatic
    candidates: int = 40
    keyword_weight: float = KEYWORD_WEIGHT


@dataclass
class _Candidate:
    chunk_id: uuid.UUID
    sources: dict[str, int] = field(default_factory=dict)  # list name → 1-based rank
    similarity: float | None = None
    keyword: float = 0.0  # text rank normalised to [0, 1] within this query
    rerank: float | None = None

    def fused(self, opts: RetrievalOptions) -> float:
        score = (self.similarity or 0.0) if opts.mode != "keyword" else 0.0
        weight = 1.0 if opts.mode == "keyword" else opts.keyword_weight
        score += weight * self.keyword
        return score + (REFERENCE_BONUS if "reference" in self.sources else 0.0)


# ---------------------------------------------------------------- candidate generators
async def _keyword(
    session: AsyncSession, kb_ids: list[uuid.UUID], query: str, limit: int
) -> list[tuple[uuid.UUID, float]]:
    terms = query_terms(query)
    if not terms:
        return []
    sql = text(
        """
        WITH q AS (
            SELECT to_tsquery('simple', coalesce(string_agg(DISTINCT quote_literal(lexeme), ' | '), '')) AS tsq
            FROM unnest(to_tsvector('simple', :t) || to_tsvector('arabic', :t) || to_tsvector('english', :t))
        )
        SELECT c.id, ts_rank_cd(c.search_tsv, q.tsq, 1) AS rank FROM chunks c, q
        WHERE c.knowledge_base_id IN :kb_ids AND c.search_tsv @@ q.tsq
        ORDER BY rank DESC, c.chunk_index
        LIMIT :limit
        """
    ).bindparams(bindparam("kb_ids", expanding=True))
    rows = list(await session.execute(sql, {"t": terms, "kb_ids": kb_ids, "limit": limit}))
    top = max((float(r.rank) for r in rows), default=0.0) or 1.0
    return [(r.id, float(r.rank) / top) for r in rows]


async def _reference(session: AsyncSession, kb_ids: list[uuid.UUID], query: str) -> list[uuid.UUID]:
    numbers = list(dict.fromkeys(_REFERENCE.findall(normalize(query))))[:5]
    if not numbers:
        return []
    sql = text(
        """
        SELECT DISTINCT ON (coalesce(section_id, id)) id FROM chunks
        WHERE knowledge_base_id IN :kb_ids AND meta->>'number' IN :nums AND kind <> 'question'
        ORDER BY coalesce(section_id, id), chunk_index
        """
    ).bindparams(bindparam("kb_ids", expanding=True), bindparam("nums", expanding=True))
    rows = await session.execute(sql, {"kb_ids": kb_ids, "nums": numbers})
    return [r.id for r in rows]


# ---------------------------------------------------------------- main entry
async def retrieve(
    session: AsyncSession, knowledge_bases: list[KnowledgeBase], query: str, opts: RetrievalOptions
) -> list[Citation]:
    if not query.strip() or opts.top_k <= 0:
        return []
    groups: dict[tuple[uuid.UUID, int], list[KnowledgeBase]] = {}
    for kb in knowledge_bases:
        if kb.embedding_model is not None and kb.embedding_dimensions:
            groups.setdefault((kb.embedding_model.id, kb.embedding_dimensions), []).append(kb)
    if not groups:
        return []

    pool = max(opts.candidates, opts.top_k * 4)
    candidates: dict[uuid.UUID, _Candidate] = {}

    def add(name: str, ids: list[uuid.UUID]) -> None:
        for rank, cid in enumerate(ids, start=1):
            candidates.setdefault(cid, _Candidate(cid)).sources.setdefault(name, rank)

    query_vectors: dict[int, list[float]] = {}
    for (_, dims), kbs in groups.items():
        kb_ids = [kb.id for kb in kbs]
        if opts.mode in ("hybrid", "semantic"):
            model = resolve(kbs[0].embedding_model)  # type: ignore[arg-type]
            try:
                vector = (await model.client.embed(model.name, [profile_for(model.name).query(query)]))[0]
            except ProviderError as exc:
                raise UpstreamError(f"Embedding failed: {exc}") from exc
            query_vectors[dims] = vector
            hits = await vector_index.nearest(session, kb_ids, dims, vector, pool)
            add("semantic", [cid for cid, _ in hits])
            for cid, sim in hits:
                candidates[cid].similarity = sim
        if opts.mode in ("hybrid", "keyword"):
            keyword_hits = await _keyword(session, kb_ids, query, pool)
            add("keyword", [cid for cid, _ in keyword_hits])
            for cid, norm_rank in keyword_hits:
                candidates[cid].keyword = norm_rank
        add("reference", await _reference(session, kb_ids, query))

    if not candidates:
        return []
    # Keyword/reference-only candidates need their similarity too (for ranking, filtering and display).
    if query_vectors:
        ids = [cid for cid, c in candidates.items() if c.similarity is None]
        if ids:
            dims_of = dict(
                (await session.execute(select(Chunk.id, Chunk.dims).where(Chunk.id.in_(ids)))).tuples().all()
            )
            by_dims: dict[int, list[uuid.UUID]] = defaultdict(list)
            for cid in ids:
                if dims_of.get(cid) in query_vectors:
                    by_dims[dims_of[cid]].append(cid)
            for dims, group in by_dims.items():
                for cid, sim in await vector_index.similarities(session, group, dims, query_vectors[dims]):
                    candidates[cid].similarity = sim
    ranked = sorted(candidates.values(), key=lambda c: c.fused(opts), reverse=True)[: max(opts.top_k * 4, 24)]

    rows = {
        r.id: r
        for r in await session.execute(
            select(
                Chunk.id,
                Chunk.section_id,
                Chunk.chunk_index,
                Chunk.content,
                Chunk.dims,
                Chunk.document_id,
                Chunk.knowledge_base_id,
                Document.filename,
                Section.heading,
                Section.content.label("section_content"),
                Section.meta.label("section_meta"),
            )
            .join(Document, Document.id == Chunk.document_id)
            .outerjoin(Section, Section.id == Chunk.section_id)
            .where(Chunk.id.in_([c.chunk_id for c in ranked]))
        )
    }
    ranked = [c for c in ranked if c.chunk_id in rows]

    if opts.rerank is not None:
        docs = [_rerank_text(rows[c.chunk_id]) for c in ranked]
        try:
            scores = await opts.rerank.client.rerank(opts.rerank.name, query, docs)
        except ProviderError as exc:
            log.warning("Reranker failed, falling back to fused ranking: %s", exc)
            scores = []
        if scores:
            for c, s in zip(ranked, scores, strict=True):
                c.rerank = s
            ranked.sort(key=lambda c: c.rerank or 0.0, reverse=True)

    kept = [c for c in ranked if _passes(c, opts)]

    citations: list[Citation] = []
    seen: set[uuid.UUID] = set()
    for c in kept:
        row = rows[c.chunk_id]
        key = row.section_id or row.id
        if key in seen:
            continue
        seen.add(key)
        citations.append(_citation(row, c))
        if len(citations) >= opts.top_k:
            break

    await _add_amendments(session, citations)
    return citations[: opts.top_k + 2]


def _passes(c: _Candidate, opts: RetrievalOptions) -> bool:
    if "reference" in c.sources:
        return True
    if c.rerank is not None:
        floor = opts.score_threshold if opts.score_threshold is not None else AUTO_MIN_RERANK
        return c.rerank >= floor
    if opts.mode == "keyword" or c.similarity is None:
        return True
    floor = opts.score_threshold if opts.score_threshold is not None else AUTO_MIN_SIMILARITY
    if c.similarity >= floor:
        return True
    return c.sources.get("keyword", 99) <= STRONG_KEYWORD_RANK and opts.score_threshold is None


def _rerank_text(row) -> str:
    head = row.heading or ""
    return f"{head}\n{row.content}" if head else row.content


def _window(content: str, snippet: str) -> str:
    if len(content) <= SECTION_MAX_CHARS:
        return content
    pos = content.find(snippet[:80]) if snippet else -1
    start = max(0, (pos if pos >= 0 else 0) - SECTION_MAX_CHARS // 3)
    return ("…" if start else "") + content[start : start + SECTION_MAX_CHARS] + "…"


def _citation(row, c: _Candidate) -> Citation:
    content = row.section_content or row.content
    score = c.rerank if c.rerank is not None else (c.similarity if c.similarity is not None else c.keyword)
    meta = row.section_meta or {}
    return Citation(
        document_id=row.document_id,
        filename=row.filename,
        chunk_index=row.chunk_index,
        content=_window(content, row.content),
        score=round(float(score), 4),
        section=row.heading or None,
        snippet=row.content if row.section_content and row.content != content else None,
        matched_by=sorted(c.sources),
        page=meta.get("page"),
    )


async def _add_amendments(session: AsyncSession, citations: list[Citation]) -> None:
    """If a cited record was amended/replaced, also cite the record that amends it (right after it)."""
    if not citations:
        return
    doc_ids = list({c.document_id for c in citations})
    rows = await session.execute(
        select(Section.document_id, Section.heading, Section.content, Section.meta, Document.filename)
        .join(Document, Document.id == Section.document_id)
        .where(Section.document_id.in_(doc_ids), Section.meta["amended_by"].astext.is_not(None))
    )
    amended = {(r.document_id, r.heading): r.meta["amended_by"] for r in rows}
    if not amended:
        return
    i = 0
    while i < len(citations):
        c = citations[i]
        target = amended.get((c.document_id, c.section or ""))
        row = None
        if target:
            row = (
                await session.execute(
                    select(Section.heading, Section.content, Section.meta)
                    .where(Section.document_id == c.document_id, Section.meta["number"].astext == str(target))
                    .limit(1)
                )
            ).first()
        if row is not None and not any(x.document_id == c.document_id and x.section == row.heading for x in citations):
            citations.insert(
                i + 1,
                Citation(
                    document_id=c.document_id,
                    filename=c.filename,
                    chunk_index=0,
                    content=_window(row.content, ""),
                    score=c.score,
                    section=row.heading or None,
                    matched_by=["amendment"],
                ),
            )
            i += 1
        i += 1


# ---------------------------------------------------------------- follow-up rewriting
REWRITE_PROMPT = (
    "You rewrite the user's LAST message into a standalone search query for a document search engine.\n"
    "Use the conversation only to resolve references (it, that, وده, دي, هو, the same…).\n"
    "Keep the user's language. Keep names, numbers, article numbers and codes exactly.\n"
    "If the last message is already standalone, return it unchanged.\n"
    "Output ONLY the query text, nothing else."
)


async def rewrite_query(model: ResolvedModel, history: list[ChatMessage], question: str) -> str:
    turns = [m for m in history if m["role"] in ("user", "assistant")][-6:]
    if not turns:
        return question
    convo = "\n".join(f"{m['role'].title()}: {m['content'][:400]}" for m in turns)
    try:
        result = await model.client.chat(
            model.name,
            [
                {"role": "system", "content": REWRITE_PROMPT},
                {"role": "user", "content": f"Conversation:\n{convo}\n\nLast message: {question}\n\nStandalone query:"},
            ],
            temperature=0.0,
            max_tokens=96,
        )
    except ProviderError as exc:
        log.warning("Query rewrite failed, using the original question: %s", exc)
        return question
    out = result.content.strip().strip('"“”«»').splitlines()[0].strip() if result.content.strip() else ""
    out = re.sub(r"^(standalone query|query|الاستعلام)\s*[:：]\s*", "", out, flags=re.I)
    if not out or len(out) > 500:
        return question
    return out
