import uuid

from sqlalchemy import ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from workbook.core.db import Base, IdMixin, TimestampMixin


class Provider(IdMixin, TimestampMixin, Base):
    __tablename__ = "providers"

    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(40))
    base_url: Mapped[str] = mapped_column(String(500))
    api_key_encrypted: Mapped[str | None] = mapped_column(Text)

    models: Mapped[list["AIModel"]] = relationship(
        back_populates="provider", cascade="all, delete-orphan", passive_deletes=True
    )


class AIModel(IdMixin, TimestampMixin, Base):
    """A model made available to Workbook (a chat, embedding, rerank or OCR model at a provider)."""

    __tablename__ = "ai_models"
    __table_args__ = (UniqueConstraint("provider_id", "name", "type"),)

    provider_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("providers.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(200))
    label: Mapped[str] = mapped_column(String(200))
    type: Mapped[str] = mapped_column(String(20))  # chat | embedding | rerank | ocr

    provider: Mapped[Provider] = relationship(back_populates="models", lazy="joined")
