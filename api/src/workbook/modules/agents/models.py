import uuid

from sqlalchemy import Boolean, Column, Float, ForeignKey, Integer, String, Table, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from workbook.core.db import Base, IdMixin, TimestampMixin
from workbook.modules.knowledge.models import KnowledgeBase
from workbook.modules.providers.models import AIModel

agent_knowledge = Table(
    "agent_knowledge",
    Base.metadata,
    Column("agent_id", UUID(as_uuid=True), ForeignKey("agents.id", ondelete="CASCADE"), primary_key=True),
    Column(
        "knowledge_base_id",
        UUID(as_uuid=True),
        ForeignKey("knowledge_bases.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    ),
)


class Agent(IdMixin, TimestampMixin, Base):
    __tablename__ = "agents"

    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    instructions: Mapped[str] = mapped_column(Text, default="You are a helpful assistant.")
    model_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ai_models.id", ondelete="SET NULL")
    )
    temperature: Mapped[float] = mapped_column(Float, default=0.3)
    max_tokens: Mapped[int | None] = mapped_column(Integer)
    top_k: Mapped[int] = mapped_column(Integer, default=4)
    welcome_message: Mapped[str] = mapped_column(Text, default="")
    # retrieval
    retrieval_mode: Mapped[str] = mapped_column(String(20), default="hybrid")  # hybrid | semantic | keyword
    score_threshold: Mapped[float | None] = mapped_column(Float)  # None = automatic
    rerank_model_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ai_models.id", ondelete="SET NULL")
    )
    query_rewrite: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )

    model: Mapped[AIModel | None] = relationship(lazy="joined", foreign_keys=[model_id])
    rerank_model: Mapped[AIModel | None] = relationship(lazy="joined", foreign_keys=[rerank_model_id])
    knowledge_bases: Mapped[list[KnowledgeBase]] = relationship(secondary=agent_knowledge, lazy="selectin")
