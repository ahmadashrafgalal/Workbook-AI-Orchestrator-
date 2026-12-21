"""Per-dimension HNSW indexes and approximate nearest-neighbour search.

pgvector can only index columns of a fixed dimension, so chunks keep an untyped
`vector` column plus a `dims` column, and we create one partial expression index
per dimension in use:

    CREATE INDEX … USING hnsw ((embedding::vector(1024)) vector_cosine_ops) WHERE dims = 1024
"""

import logging
import uuid

from sqlalchemy import bindparam, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

log = logging.getLogger(__name__)
_known: set[int] = set()


def _dims(value: int) -> int:
    if not isinstance(value, int) or not 1 <= value <= 16000:
        raise ValueError(f"Invalid embedding dimension: {value!r}")
    return value


async def ensure_hnsw_index(engine: AsyncEngine, dims: int) -> None:
    """Create the HNSW index for a dimension once (concurrently, without blocking writes)."""
    dims = _dims(dims)
    if dims in _known:
        return
    if dims > 2000:
        # HNSW on `vector` supports up to 2000 dims; larger models fall back to exact search.
        log.warning("Embedding dimension %d exceeds HNSW limit; using exact search", dims)
        _known.add(dims)
        return
    async with engine.connect() as conn:
        conn = await conn.execution_options(isolation_level="AUTOCOMMIT")
        await conn.execute(
            text(
                f"CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_chunks_hnsw_{dims} ON chunks "
                f"USING hnsw ((embedding::vector({dims})) vector_cosine_ops) WHERE dims = {dims}"
            )
        )
    _known.add(dims)
    log.info("HNSW index ready for %d-dimensional embeddings", dims)


async def nearest(
    session: AsyncSession, knowledge_base_ids: list[uuid.UUID], dims: int, query_vector: list[float], limit: int
) -> list[tuple[uuid.UUID, float]]:
    """Return (chunk_id, cosine_similarity) pairs, best first."""
    dims = _dims(dims)
    if len(query_vector) != dims:
        raise ValueError("Query vector dimension does not match the knowledge base")
    # Keep scanning the index until enough rows survive the knowledge-base filter (pgvector ≥ 0.8).
    await session.execute(text("SELECT set_config('hnsw.iterative_scan', 'relaxed_order', true)"))
    await session.execute(text("SELECT set_config('hnsw.ef_search', '100', true)"))
    vector_literal = "[" + ",".join(repr(float(x)) for x in query_vector) + "]"
    # `dims` is a validated int (see _dims); user input only travels as bound parameters.
    sql = f"""
        SELECT id, 1 - (embedding::vector({dims}) <=> CAST(:q AS vector({dims}))) AS score
        FROM chunks
        WHERE dims = {dims} AND knowledge_base_id IN :kb_ids
        ORDER BY embedding::vector({dims}) <=> CAST(:q AS vector({dims}))
        LIMIT :limit
        """  # noqa: S608
    stmt = text(sql).bindparams(bindparam("kb_ids", expanding=True))
    rows = await session.execute(stmt, {"q": vector_literal, "kb_ids": knowledge_base_ids, "limit": limit})
    return [(row.id, float(row.score)) for row in rows]


async def similarities(
    session: AsyncSession, chunk_ids: list[uuid.UUID], dims: int, query_vector: list[float]
) -> list[tuple[uuid.UUID, float]]:
    """Exact cosine similarity of specific chunks (e.g. keyword-only hits) to the query."""
    dims = _dims(dims)
    if not chunk_ids:
        return []
    vector_literal = "[" + ",".join(repr(float(x)) for x in query_vector) + "]"
    sql = f"""
        SELECT id, 1 - (embedding::vector({dims}) <=> CAST(:q AS vector({dims}))) AS score
        FROM chunks WHERE dims = {dims} AND id IN :ids
        """  # noqa: S608
    stmt = text(sql).bindparams(bindparam("ids", expanding=True))
    rows = await session.execute(stmt, {"q": vector_literal, "ids": chunk_ids})
    return [(row.id, float(row.score)) for row in rows]
