import uuid

from pydantic import Field

from workbook.core.schemas import Entity, Schema
from workbook.modules.knowledge.schemas import Citation


class ChatIn(Schema):
    message: str = Field(min_length=1, max_length=32000)
    conversation_id: uuid.UUID | None = None
    stream: bool = False


class ConversationOut(Entity):
    agent_id: uuid.UUID
    title: str
    source: str
    message_count: int


class MessageOut(Entity):
    role: str
    content: str
    citations: list[Citation]
    prompt_tokens: int
    completion_tokens: int
    latency_ms: int | None


class ChatAnswer(Schema):
    answer: str
    conversation_id: uuid.UUID
    message_id: uuid.UUID
    citations: list[Citation]
    usage: dict
