import uuid

from pgvector.sqlalchemy import Vector
from sqlalchemy import Computed, ForeignKey, Index, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR, UUID
from sqlalchemy.orm import Mapped, deferred, mapped_column, relationship

from workbook.core.db import Base, IdMixin, TimestampMixin
from workbook.modules.providers.models import AIModel


class KnowledgeBase(IdMixin, TimestampMixin, Base):
    __tablename__ = "knowledge_bases"

    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    embedding_model_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ai_models.id", ondelete="RESTRICT")
    )
    # Fixed by the first embedded document; every chunk in this base has this dimension.
    embedding_dimensions: Mapped[int | None] = mapped_column(Integer)
    chunk_size: Mapped[int] = mapped_column(Integer, default=1000)
    chunk_overlap: Mapped[int] = mapped_column(Integer, default=150)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )

    embedding_model: Mapped[AIModel | None] = relationship(lazy="joined")


class Document(IdMixin, TimestampMixin, Base):
    __tablename__ = "documents"
    __table_args__ = (UniqueConstraint("knowledge_base_id", "sha256"),)

    knowledge_base_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("knowledge_bases.id", ondelete="CASCADE"), index=True
    )
    filename: Mapped[str] = mapped_column(String(255))
    storage_key: Mapped[str] = mapped_column(String(500))
    content_type: Mapped[str] = mapped_column(String(120))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(20), default="queued")  # queued | processing | ready | failed
    error: Mapped[str | None] = mapped_column(Text)
    chunk_count: Mapped[int] = mapped_column(Integer, default=0)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )


# Lexical index: exact tokens (codes, numbers, names) plus Arabic and English stems, over text that
# `textnorm.index_text` already normalised. Kept as a generated column so it can never drift from the text.
SEARCH_TSV_SQL = (
    "setweight(to_tsvector('simple'::regconfig, search_text), 'A') || "
    "to_tsvector('arabic'::regconfig, search_text) || to_tsvector('english'::regconfig, search_text)"
)


class Section(IdMixin, Base):
    """A parent passage that follows the document's structure: a heading's text, a JSON record, table rows.

    Children (`Chunk`) are what retrieval matches; the section is what the language model reads.
    """

    __tablename__ = "sections"

    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    knowledge_base_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("knowledge_bases.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(Integer)
    heading: Mapped[str] = mapped_column(Text, default="")
    content: Mapped[str] = mapped_column(Text)
    meta: Mapped[dict] = mapped_column(JSONB, default=dict)


class Chunk(IdMixin, Base):
    """An embedded, keyword-indexed retrieval unit (child of a `Section`).

    The vector column is dimension-agnostic so different embedding models can coexist;
    per-dimension HNSW indexes (see `vector_index.ensure_hnsw_index`) keep search fast.
    """

    __tablename__ = "chunks"
    __table_args__ = (
        Index("ix_chunks_kb_dims", "knowledge_base_id", "dims"),
        Index("ix_chunks_search_tsv", "search_tsv", postgresql_using="gin"),
        Index("ix_chunks_meta_number", "knowledge_base_id", text("(meta->>'number')")),
    )

    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    knowledge_base_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("knowledge_bases.id", ondelete="CASCADE")
    )
    section_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sections.id", ondelete="CASCADE"), index=True
    )
    chunk_index: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(20), default="chunk")  # chunk | row | question
    content: Mapped[str] = mapped_column(Text)
    meta: Mapped[dict] = mapped_column(JSONB, default=dict)
    search_text: Mapped[str] = mapped_column(Text, default="")
    search_tsv = deferred(mapped_column(TSVECTOR, Computed(SEARCH_TSV_SQL, persisted=True)))
    dims: Mapped[int] = mapped_column(Integer)
    embedding = mapped_column(Vector(), nullable=False)
