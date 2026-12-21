"""Model-provider abstraction. Services depend on these protocols, never on a vendor SDK."""

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Literal, Protocol, TypedDict


class ChatMessage(TypedDict):
    role: Literal["system", "user", "assistant"]
    content: str


@dataclass
class Usage:
    prompt_tokens: int = 0
    completion_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens


@dataclass
class ChatResult:
    content: str
    usage: Usage = field(default_factory=Usage)


@dataclass
class StreamDelta:
    """One streamed piece. The final item has `content=""` and carries usage when the provider reports it."""

    content: str
    usage: Usage | None = None


class ProviderError(Exception):
    """The provider failed or could not be reached (message is safe to show to admins)."""


class LLMClient(Protocol):
    async def list_models(self) -> list[str]: ...

    async def embed(self, model: str, texts: list[str]) -> list[list[float]]: ...

    async def rerank(self, model: str, query: str, documents: list[str]) -> list[float]: ...

    async def chat(
        self, model: str, messages: list[ChatMessage], *, temperature: float, max_tokens: int | None = None
    ) -> ChatResult: ...

    def stream_chat(
        self, model: str, messages: list[ChatMessage], *, temperature: float, max_tokens: int | None = None
    ) -> AsyncIterator[StreamDelta]: ...


@dataclass(frozen=True)
class PullProgress:
    status: str
    completed: int | None
    total: int | None


class ModelManager(Protocol):
    """Optional capability: servers that can download/delete models at runtime (Ollama)."""

    def pull(self, model: str) -> AsyncIterator[PullProgress]: ...

    async def delete(self, model: str) -> None: ...
