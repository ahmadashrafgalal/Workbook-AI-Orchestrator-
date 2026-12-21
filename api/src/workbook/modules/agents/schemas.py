import uuid
from datetime import datetime

from pydantic import Field

from workbook.core.schemas import Entity, Name, Schema
from workbook.modules.knowledge.schemas import RetrievalMode


class AgentIn(Schema):
    name: Name
    description: str = Field(default="", max_length=2000)
    instructions: str | None = Field(default=None, max_length=32000)
    model_id: uuid.UUID | None = None
    temperature: float = Field(default=0.3, ge=0, le=2)
    max_tokens: int | None = Field(default=None, ge=1, le=32000)
    top_k: int = Field(default=4, ge=0, le=20)
    welcome_message: str = Field(default="", max_length=2000)
    knowledge_base_ids: list[uuid.UUID] = Field(default_factory=list, max_length=20)
    retrieval_mode: RetrievalMode = "hybrid"
    score_threshold: float | None = Field(default=None, ge=-1, le=1)
    rerank_model_id: uuid.UUID | None = None
    query_rewrite: bool = True


class AgentPatch(Schema):
    name: Name | None = None
    description: str | None = Field(default=None, max_length=2000)
    instructions: str | None = Field(default=None, max_length=32000)
    model_id: uuid.UUID | None = None
    temperature: float | None = Field(default=None, ge=0, le=2)
    max_tokens: int | None = Field(default=None, ge=1, le=32000)
    top_k: int | None = Field(default=None, ge=0, le=20)
    welcome_message: str | None = Field(default=None, max_length=2000)
    knowledge_base_ids: list[uuid.UUID] | None = Field(default=None, max_length=20)
    retrieval_mode: RetrievalMode | None = None
    score_threshold: float | None = Field(default=None, ge=-1, le=1)
    rerank_model_id: uuid.UUID | None = None
    query_rewrite: bool | None = None


class AgentOut(Entity):
    updated_at: datetime
    name: str
    description: str
    instructions: str
    model_id: uuid.UUID | None
    model_label: str | None
    temperature: float
    max_tokens: int | None
    top_k: int
    welcome_message: str
    knowledge_base_ids: list[uuid.UUID]
    retrieval_mode: str
    score_threshold: float | None
    rerank_model_id: uuid.UUID | None
    rerank_model_label: str | None
    query_rewrite: bool
    api_key_count: int
