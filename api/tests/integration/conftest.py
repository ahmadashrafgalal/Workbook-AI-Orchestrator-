import hashlib
import math
import os
import re
from collections.abc import AsyncIterator

import httpx
import pytest
from sqlalchemy import text

from workbook.core.ratelimit import MemoryRateLimiter, set_rate_limiter
from workbook.infrastructure.llm.base import ChatResult, StreamDelta, Usage

if not os.environ.get("TEST_DATABASE_URL"):
    pytest.skip("TEST_DATABASE_URL is not set", allow_module_level=True)

DIMS = 64


class FakeLLM:
    """Deterministic stand-in for a provider: hashed bag-of-words embeddings and an echoing chat model."""

    def __init__(self, *_: object) -> None:
        pass

    async def list_models(self) -> list[str]:
        return ["fake-chat", "fake-embed", "fake-rerank"]

    async def embed(self, model: str, texts: list[str]) -> list[list[float]]:
        out = []
        for t in texts:
            v = [0.0] * DIMS
            for word in re.findall(r"\w+", t.lower()):
                v[int(hashlib.md5(word.encode()).hexdigest(), 16) % DIMS] += 1.0  # noqa: S324
            norm = math.sqrt(sum(x * x for x in v)) or 1.0
            out.append([x / norm for x in v])
        return out

    async def rerank(self, model: str, query: str, documents: list[str]) -> list[float]:
        """Word-overlap relevance in [0, 1]: enough to check that reranking reorders and filters."""
        q = set(re.findall(r"\w+", query.lower()))
        return [len(q & set(re.findall(r"\w+", d.lower()))) / (len(q) or 1) for d in documents]

    def _answer(self, messages: list[dict]) -> str:
        has_context = "<passage" in messages[0]["content"]
        return f"Answer to: {messages[-1]['content']} (context={'yes' if has_context else 'no'})"

    async def chat(self, model: str, messages: list[dict], **_: object) -> ChatResult:
        return ChatResult(self._answer(messages), Usage(prompt_tokens=11, completion_tokens=7))

    async def stream_chat(self, model: str, messages: list[dict], **_: object) -> AsyncIterator[StreamDelta]:
        for word in self._answer(messages).split(" "):
            yield StreamDelta(word + " ")
        yield StreamDelta("", Usage(prompt_tokens=11, completion_tokens=7))


@pytest.fixture(scope="session", autouse=True)
async def database() -> AsyncIterator[None]:
    import workbook.models  # noqa: F401
    from workbook.core.db import Base, dispose_engine, get_engine

    engine = get_engine()
    async with engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield
    await dispose_engine()


@pytest.fixture(scope="session", autouse=True)
def fake_providers() -> None:
    import workbook.modules.providers.service as provider_service

    provider_service.make_client = FakeLLM  # type: ignore[assignment]
    set_rate_limiter(MemoryRateLimiter())


@pytest.fixture(scope="session")
async def client() -> AsyncIterator[httpx.AsyncClient]:
    from workbook.main import app

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as c:
        yield c


async def run_jobs() -> int:
    """Drain the job queue the way the worker does."""
    from workbook.worker.main import run_one

    n = 0
    while await run_one("test-worker"):
        n += 1
    return n
