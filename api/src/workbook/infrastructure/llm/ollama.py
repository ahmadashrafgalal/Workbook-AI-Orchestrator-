"""Ollama model management through its native API (download / delete models at runtime)."""

import json
from collections.abc import AsyncIterator

import httpx

from workbook.infrastructure.llm.base import ProviderError, PullProgress
from workbook.infrastructure.llm.http import get_http_client


class OllamaModelManager:
    def __init__(self, openai_base_url: str) -> None:
        root = openai_base_url.rstrip("/")
        self.root = root[:-3] if root.endswith("/v1") else root

    async def pull(self, model: str) -> AsyncIterator[PullProgress]:
        timeout = httpx.Timeout(connect=10.0, read=None, write=60.0, pool=30.0)  # large models take a while
        try:
            async with get_http_client().stream(
                "POST", self.root + "/api/pull", json={"model": model, "stream": True}, timeout=timeout
            ) as resp:
                if resp.status_code >= 400:
                    await resp.aread()
                    raise ProviderError(f"Ollama returned {resp.status_code}: {resp.text[:300]}")
                async for line in resp.aiter_lines():
                    if not line.strip():
                        continue
                    try:
                        data = json.loads(line)
                    except ValueError:
                        continue
                    if data.get("error"):
                        raise ProviderError(str(data["error"])[:300])
                    yield PullProgress(data.get("status", ""), data.get("completed"), data.get("total"))
        except httpx.HTTPError as exc:
            raise ProviderError(f"Cannot reach Ollama at {self.root}: {type(exc).__name__}") from exc

    async def delete(self, model: str) -> None:
        try:
            resp = await get_http_client().request("DELETE", self.root + "/api/delete", json={"model": model})
        except httpx.HTTPError as exc:
            raise ProviderError(f"Cannot reach Ollama at {self.root}: {type(exc).__name__}") from exc
        if resp.status_code == 404:
            return  # already gone
        if resp.status_code >= 400:
            raise ProviderError(f"Ollama returned {resp.status_code}: {resp.text[:300]}")
