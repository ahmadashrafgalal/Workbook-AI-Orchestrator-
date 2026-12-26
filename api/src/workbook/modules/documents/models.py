"""Document intelligence: custom classification and custom extraction projects."""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from workbook.core.db import Base, IdMixin, TimestampMixin


def _fk(target: str, ondelete: str) -> ForeignKey:
    return ForeignKey(target, ondelete=ondelete)


class DocProject(IdMixin, TimestampMixin, Base):
    __tablename__ = "doc_projects"

    kind: Mapped[str] = mapped_column(String(20))  # classification | extraction
    name: Mapped[str] = mapped_column(String(200))
    slug: Mapped[str] = mapped_column(String(64), unique=True)  # used in public API paths
    description: Mapped[str] = mapped_column(Text, default="")
    # The model that reads text from page images (an `ocr` model on the Models page).
    reading_model_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), _fk("ai_models.id", "SET NULL"))
    min_confidence: Mapped[float] = mapped_column(Float, default=0.8)


class DocType(IdMixin, TimestampMixin, Base):
    """A document type of a classification project."""

    __tablename__ = "doc_types"
    __table_args__ = (UniqueConstraint("project_id", "name"),)

    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), _fk("doc_projects.id", "CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(64))
    description: Mapped[str] = mapped_column(Text, default="")
    min_confidence: Mapped[float | None] = mapped_column(Float)  # null = the project's
    # Files accepted as this type continue to this extraction project's active model.
    extraction_project_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), _fk("doc_projects.id", "SET NULL")
    )


class DocField(IdMixin, TimestampMixin, Base):
    """A field of an extraction project."""

    __tablename__ = "doc_fields"
    __table_args__ = (UniqueConstraint("project_id", "name"),)

    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), _fk("doc_projects.id", "CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(20))  # field | selectionMark | signature | table
    value_type: Mapped[str] = mapped_column(String(20), default="string")
    columns: Mapped[list] = mapped_column(JSONB, default=list)  # tables: [{"name", "value_type"}]
    color: Mapped[str] = mapped_column(String(9))
    position: Mapped[int] = mapped_column(Integer, default=0)


class DocFile(IdMixin, TimestampMixin, Base):
    __tablename__ = "doc_files"
    __table_args__ = (Index("ix_doc_files_project_id_purpose", "project_id", "purpose"),)

    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), _fk("doc_projects.id", "CASCADE"))
    purpose: Mapped[str] = mapped_column(String(10), default="sample")  # sample | run
    filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(60))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    pages: Mapped[list] = mapped_column(JSONB)  # [{"width", "height", "unit"}]
    doc_type_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), _fk("doc_types.id", "SET NULL"), index=True
    )
    held_out: Mapped[bool] = mapped_column(Boolean, default=False)  # only measures quality, never trained on

    @property
    def storage_prefix(self) -> str:
        return f"documents/{self.project_id}/{self.id}"


class DocRead(IdMixin, TimestampMixin, Base):
    """What a reading model saw on one page. Cached so a page is read once per reading model."""

    __tablename__ = "doc_reads"
    __table_args__ = (UniqueConstraint("file_id", "page", "reading_model_id"),)

    file_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), _fk("doc_files.id", "CASCADE"))
    page: Mapped[int] = mapped_column(Integer)
    reading_model_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), _fk("ai_models.id", "CASCADE"), index=True)
    content: Mapped[dict] = mapped_column(JSONB)


class DocLabel(IdMixin, TimestampMixin, Base):
    __tablename__ = "doc_labels"

    file_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), _fk("doc_files.id", "CASCADE"), index=True)
    field_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), _fk("doc_fields.id", "CASCADE"), index=True)
    row: Mapped[int | None] = mapped_column(Integer)  # table cells only
    column: Mapped[str | None] = mapped_column(String(64))
    value: Mapped[str] = mapped_column(Text, default="")  # selection marks: selected | unselected; signatures alike
    # [{"page", "polygon"}], polygon = 8 numbers in 0..1 of the page size
    regions: Mapped[list] = mapped_column(JSONB, default=list)


class DocModel(IdMixin, TimestampMixin, Base):
    """One trained version. `name` is the model ID used in the public API."""

    __tablename__ = "doc_models"
    __table_args__ = (
        UniqueConstraint("name", "version"),
        Index("uq_doc_models_active", "project_id", unique=True, postgresql_where=text("is_active")),
    )

    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), _fk("doc_projects.id", "CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(64))
    version: Mapped[int] = mapped_column(Integer)
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="training")  # training | ready | failed
    error: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)
    reading_model_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), _fk("ai_models.id", "SET NULL"))
    dataset: Mapped[dict] = mapped_column(JSONB)  # frozen copy of types/fields and labels at training time
    artifact: Mapped[dict | None] = mapped_column(JSONB)  # what training learned
    metrics: Mapped[dict | None] = mapped_column(JSONB)
    pages_done: Mapped[int] = mapped_column(Integer, default=0)
    pages_total: Mapped[int] = mapped_column(Integer, default=0)
    trained_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DocApiKey(IdMixin, TimestampMixin, Base):
    """A project-scoped key for the public API. Only a keyed hash of the secret is stored."""

    __tablename__ = "doc_api_keys"

    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), _fk("doc_projects.id", "CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    prefix: Mapped[str] = mapped_column(String(20))
    key_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), _fk("users.id", "SET NULL"))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DocRun(IdMixin, TimestampMixin, Base):
    """One analysis. Its id is the public `operation_id`. Deleted with its file after the retention period."""

    __tablename__ = "doc_runs"
    __table_args__ = (Index("ix_doc_runs_project_id_created_at", "project_id", "created_at"),)

    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), _fk("doc_projects.id", "CASCADE"))
    file_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), _fk("doc_files.id", "CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(20))  # classify | extract | workflow
    source: Mapped[str] = mapped_column(String(10))  # studio | api
    model_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), _fk("doc_models.id", "CASCADE"), index=True)
    extraction_model_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), _fk("doc_models.id", "CASCADE"), index=True
    )
    page_numbers: Mapped[list] = mapped_column(JSONB)
    split: Mapped[str] = mapped_column(String(10), default="none")  # none | auto | perPage
    expected_type: Mapped[str | None] = mapped_column(String(64))
    detected_type: Mapped[str | None] = mapped_column(String(64))
    confidence: Mapped[float | None] = mapped_column(Float)
    # queued | running | succeeded | rejected | needs_review | failed
    status: Mapped[str] = mapped_column(String(20), default="queued", index=True)
    reason: Mapped[str | None] = mapped_column(String(60))
    error: Mapped[str | None] = mapped_column(Text)
    result: Mapped[dict | None] = mapped_column(JSONB)
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), _fk("users.id", "SET NULL"))
    reviewed_type: Mapped[str | None] = mapped_column(String(64))
