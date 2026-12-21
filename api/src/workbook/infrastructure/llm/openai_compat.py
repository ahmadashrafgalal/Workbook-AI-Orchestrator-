"""Client for the OpenAI-compatible protocol.

Ollama, OpenAI, Google Gemini (/openai endpoint), Azure-style gateways, vLLM, LM Studio,
Groq, DeepSeek, OpenRouter… all speak it, so one well-tested client covers every provider.
"""

import json
from collections.abc import AsyncIterator

import httpx

from workbook.infrastructure.llm.base import ChatMessage, ChatResult, ProviderError, StreamDelta, Usage
from workbook.infrastructure.llm.http import get_http_client


def _error_text(resp: httpx.Response) -> str:
    try:
        data = resp.json()
        if isinstance(data, list) and data:
            data = data[0]
        err = data.get("error", data) if isinstance(data, dict) else data
        if isinstance(err, dict):
            err = err.get("message") or json.dumps(err)
        return f"Provider returned {resp.status_code}: {str(err)[:400]}"
    except (ValueError, AttributeError):
        return f"Provider returned {resp.status_code}: {resp.text[:400]}"


def _usage(data: dict | None) -> Usage | None:
    if not data:
        return None
    return Usage(int(data.get("prompt_tokens") or 0), int(data.get("completion_tokens") or 0))


class ThinkFilter:
    """Removes inline <think>…</think> reasoning that some local models emit.

    Streaming-safe: a tag split across chunks ("<thi" + "nk>") is held back until it can be decided.
    """

    OPEN, CLOSE = "<think>", "</think>"

    def __init__(self) -> None:
        self.inside = False
        self.pending = ""

    @staticmethod
    def _partial_suffix(text: str, tag: str) -> int:
        """Length of the longest suffix of `text` that is a proper prefix of `tag`."""
        for n in range(min(len(tag) - 1, len(text)), 0, -1):
            if text.endswith(tag[:n]):
                return n
        return 0

    def __call__(self, text: str) -> str:
        text, self.pending = self.pending + text, ""
        out: list[str] = []
        while text:
            tag = self.CLOSE if self.inside else self.OPEN
            pos = text.find(tag)
            if pos == -1:
                keep = self._partial_suffix(text, tag)
                if not self.inside:
                    out.append(text[: len(text) - keep])
                self.pending = text[len(text) - keep :] if keep else ""
                break
            if not self.inside:
                out.append(text[:pos])
            text = text[pos + len(tag) :]
            if self.inside:
                text = text.lstrip()
            self.inside = not self.inside
        return "".join(out)

    def flush(self) -> str:
        """Release held-back text at the end of a stream (never reasoning)."""
        rest, self.pending = ("" if self.inside else self.pending), ""
        return rest


class OpenAICompatibleClient:
    def __init__(self, base_url: str, api_key: str | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.headers = {"Content-Type": "application/json"}
        if api_key:
            self.headers["Authorization"] = f"Bearer {api_key}"

    async def _post(self, path: str, body: dict) -> dict:
        try:
            resp = await get_http_client().post(self.base_url + path, headers=self.headers, json=body)
        except httpx.HTTPError as exc:
            raise ProviderError(f"Cannot reach {self.base_url}: {type(exc).__name__}") from exc
        if resp.status_code >= 400:
            raise ProviderError(_error_text(resp))
        return resp.json()

    async def rerank(self, model: str, query: str, documents: list[str]) -> list[float]:
        """Relevance score per document (same order), via a `/rerank` endpoint.

        Speaks both dialects in use: Cohere/Jina/vLLM/Infinity (`documents` → `results[].relevance_score`)
        and Hugging Face TEI (`texts` → `[{index, score}]`). Point the provider's base URL at the server root.
        """
        if not documents:
            return []
        root = self.base_url.removesuffix("/v1")
        url = root + "/rerank"
        client = get_http_client()
        try:
            resp = await client.post(
                url, headers=self.headers, json={"model": model, "query": query, "documents": documents}
            )
            if resp.status_code in (404, 405, 413, 422):
                resp = await client.post(
                    url, headers=self.headers, json={"query": query, "texts": documents, "truncate": True}
                )
        except httpx.HTTPError as exc:
            raise ProviderError(f"Cannot reach {root}: {type(exc).__name__}") from exc
        if resp.status_code >= 400:
            raise ProviderError(_error_text(resp))
        data = resp.json()
        items = data.get("results", data.get("data", [])) if isinstance(data, dict) else data
        scores = [0.0] * len(documents)
        for item in items:
            i = int(item.get("index", -1))
            if 0 <= i < len(scores):
                scores[i] = float(item.get("relevance_score", item.get("score", 0.0)))
        return scores

    async def list_models(self) -> list[str]:
        try:
            resp = await get_http_client().get(self.base_url + "/models", headers=self.headers)
        except httpx.HTTPError as exc:
            raise ProviderError(f"Cannot reach {self.base_url}: {type(exc).__name__}") from exc
        if resp.status_code >= 400:
            raise ProviderError(_error_text(resp))
        data = resp.json().get("data", [])
        return sorted({str(m["id"]).removeprefix("models/") for m in data if m.get("id")})

    async def embed(self, model: str, texts: list[str]) -> list[list[float]]:
        data = await self._post("/embeddings", {"model": model, "input": texts})
        items = sorted(data.get("data", []), key=lambda d: d.get("index", 0))
        vectors = [item["embedding"] for item in items]
        if len(vectors) != len(texts):
            raise ProviderError("Embedding provider returned an unexpected number of vectors")
        return vectors

    async def chat(
        self, model: str, messages: list[ChatMessage], *, temperature: float, max_tokens: int | None = None
    ) -> ChatResult:
        body: dict = {"model": model, "messages": messages, "temperature": temperature, "stream": False}
        if max_tokens:
            body["max_tokens"] = max_tokens
        data = await self._post("/chat/completions", body)
        try:
            content = data["choices"][0]["message"].get("content") or ""
        except (KeyError, IndexError) as exc:
            raise ProviderError("Provider returned an unexpected response") from exc
        think = ThinkFilter()
        return ChatResult((think(content) + think.flush()).strip(), _usage(data.get("usage")) or Usage())

    async def stream_chat(
        self, model: str, messages: list[ChatMessage], *, temperature: float, max_tokens: int | None = None
    ) -> AsyncIterator[StreamDelta]:
        body: dict = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if max_tokens:
            body["max_tokens"] = max_tokens
        think = ThinkFilter()
        usage: Usage | None = None
        try:
            async with get_http_client().stream(
                "POST", self.base_url + "/chat/completions", headers=self.headers, json=body
            ) as resp:
                if resp.status_code >= 400:
                    await resp.aread()
                    raise ProviderError(_error_text(resp))
                async for line in resp.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    payload = line[5:].strip()
                    if payload == "[DONE]":
                        break
                    try:
                        chunk = json.loads(payload)
                    except ValueError:
                        continue
                    if chunk.get("error"):
                        raise ProviderError(str(chunk["error"])[:400])
                    usage = _usage(chunk.get("usage")) or usage
                    for choice in chunk.get("choices") or []:
                        text = think((choice.get("delta") or {}).get("content") or "")
                        if text:
                            yield StreamDelta(text)
        except httpx.HTTPError as exc:
            raise ProviderError(f"Connection to {self.base_url} failed: {type(exc).__name__}") from exc
        if rest := think.flush():
            yield StreamDelta(rest)
        yield StreamDelta("", usage)
