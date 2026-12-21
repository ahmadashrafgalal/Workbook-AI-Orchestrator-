import uuid
from typing import Literal

from pydantic import Field, model_validator

from workbook.core.schemas import Entity, Name, Schema


class KnowledgeIn(Schema):
    name: Name
    description: str = Field(default="", max_length=2000)
    embedding_model_id: uuid.UUID
    # Size of the child passages that are matched (parents follow the document structure).
    chunk_size: int = Field(default=600, ge=200, le=8000)
    chunk_overlap: int = Field(default=100, ge=0, le=2000)

    @model_validator(mode="after")
    def _overlap(self) -> "KnowledgeIn":
        self.chunk_overlap = min(self.chunk_overlap, self.chunk_size // 2)
        return self


class KnowledgePatch(Schema):
    name: Name | None = None
    description: str | None = Field(default=None, max_length=2000)


class KnowledgeOut(Entity):
    name: str
    description: str
    embedding_model_id: uuid.UUID | None
    embedding_model_label: str | None
    embedding_dimensions: int | None
    chunk_size: int
    chunk_overlap: int
    document_count: int
    chunk_count: int


class DocumentOut(Entity):
    knowledge_base_id: uuid.UUID
    filename: str
    content_type: str
    size_bytes: int
    status: str
    error: str | None
    chunk_count: int


RetrievalMode = Literal["hybrid", "semantic", "keyword"]


class HistoryMessage(Schema):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=8000)


class SearchIn(Schema):
    query: str = Field(min_length=1, max_length=4000)
    top_k: int = Field(default=5, ge=1, le=20)
    mode: RetrievalMode = "hybrid"
    score_threshold: float | None = Field(default=None, ge=-1, le=1)
    rerank_model_id: uuid.UUID | None = None
    # How much an exact keyword match adds to similarity in hybrid mode (advanced; default 0.1).
    keyword_weight: float | None = Field(default=None, ge=0, le=1)
    # Earlier turns; when given, a chat model rewrites the query into a standalone one first.
    history: list[HistoryMessage] = Field(default_factory=list, max_length=20)


class Citation(Schema):
    document_id: uuid.UUID
    filename: str
    chunk_index: int
    content: str  # the passage given to the model (the whole section when available)
    score: float
    section: str | None = None  # heading path, e.g. "Leave › Annual leave"
    snippet: str | None = None  # the exact child passage that matched, when it differs from content
    matched_by: list[str] = Field(default_factory=list)  # semantic | keyword | reference | amendment
    page: int | None = None


class SearchOut(Schema):
    query: str
    rewritten_query: str | None = None
    mode: RetrievalMode
    reranked: bool = False
    results: list[Citation]
