"""Public API for applications, authenticated with agent-scoped API keys.

`/v1/chat/completions` is OpenAI-compatible so any OpenAI SDK works by changing base_url and api_key.
"""

import json
import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from workbook.core.config import get_settings
from workbook.core.errors import Unauthorized, ValidationFailed
from workbook.core.http import DbSession, sse_response
from workbook.core.ratelimit import get_rate_limiter
from workbook.infrastructure.llm.base import ChatMessage
from workbook.modules.agents.models import Agent
from workbook.modules.apikeys.models import ApiKey
from workbook.modules.apikeys.service import ApiKeyService
from workbook.modules.chat.router import chat_sse
from workbook.modules.chat.schemas import ChatAnswer, ChatIn
from workbook.modules.chat.service import ChatService
from workbook.modules.identity.deps import bearer_token

router = APIRouter(prefix="/v1", tags=["public"])


@dataclass
class KeyContext:
    key: ApiKey
    agent: Agent


async def key_context(request: Request, session: DbSession) -> KeyContext:
    secret = bearer_token(request)
    if not secret:
        raise Unauthorized("Missing API key. Send 'Authorization: Bearer wb-…'")
    key, agent = await ApiKeyService(session).authenticate(secret)
    await get_rate_limiter().hit(f"apikey:{key.id}", get_settings().public_api_rate_limit, 60)
    return KeyContext(key, agent)


Key = Annotated[KeyContext, Depends(key_context)]


@router.get("/models")
async def list_models(ctx: Key) -> dict:
    return {
        "object": "list",
        "data": [
            {
                "id": str(ctx.agent.id),
                "object": "model",
                "created": int(ctx.agent.created_at.timestamp()),
                "owned_by": "workbook",
                "name": ctx.agent.name,
            }
        ],
    }


@router.post("/chat", response_model=None)
async def chat(body: ChatIn, ctx: Key, session: DbSession) -> ChatAnswer | StreamingResponse:
    prepared = await ChatService(session).prepare(
        ctx.agent, body.message, conversation_id=body.conversation_id, source="api", api_key_id=ctx.key.id
    )
    if body.stream:
        return sse_response(chat_sse(prepared))
    answer, message_id, usage = await ChatService.complete(prepared)
    return ChatAnswer(
        answer=answer,
        conversation_id=prepared.conversation_id,
        message_id=message_id,
        citations=prepared.citations,
        usage={"prompt_tokens": usage.prompt_tokens, "completion_tokens": usage.completion_tokens},
    )


# ---------- OpenAI-compatible ----------


class OpenAIMessage(BaseModel):
    role: Literal["system", "user", "assistant", "tool", "developer"]
    content: Any = ""


class ChatCompletionIn(BaseModel):
    model: str | None = None  # ignored: the API key selects the agent
    messages: list[OpenAIMessage] = Field(min_length=1, max_length=200)
    stream: bool = False
    temperature: float | None = Field(default=None, ge=0, le=2)


def _text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):  # [{"type": "text", "text": "..."}]
        return "".join(p.get("text", "") for p in content if isinstance(p, dict) and p.get("type") == "text")
    return ""


@router.post("/chat/completions", response_model=None)
async def chat_completions(body: ChatCompletionIn, ctx: Key, session: DbSession) -> dict | StreamingResponse:
    turns = [{"role": m.role, "content": _text(m.content)} for m in body.messages]
    last_user = next((i for i in range(len(turns) - 1, -1, -1) if turns[i]["role"] == "user"), None)
    if last_user is None or not turns[last_user]["content"].strip():
        raise ValidationFailed("messages must contain a non-empty user message")
    # The agent's own instructions are authoritative; caller system messages are not forwarded.
    history: list[ChatMessage] = [
        {"role": t["role"], "content": t["content"]}  # type: ignore[typeddict-item]
        for t in turns[:last_user]
        if t["role"] in {"user", "assistant"}
    ]
    prepared = await ChatService(session).prepare(
        ctx.agent, turns[last_user]["content"], source="api", api_key_id=ctx.key.id, history=history
    )
    completion_id = f"chatcmpl-{uuid.uuid4().hex}"
    created = int(time.time())
    model_id = str(ctx.agent.id)

    if not body.stream:
        answer, _, usage = await ChatService.complete(prepared, body.temperature)
        return {
            "id": completion_id,
            "object": "chat.completion",
            "created": created,
            "model": model_id,
            "choices": [{"index": 0, "message": {"role": "assistant", "content": answer}, "finish_reason": "stop"}],
            "usage": {
                "prompt_tokens": usage.prompt_tokens,
                "completion_tokens": usage.completion_tokens,
                "total_tokens": usage.total_tokens,
            },
            "citations": [c.model_dump(mode="json") for c in prepared.citations],
        }

    def chunk(delta: dict, finish: str | None = None, usage: dict | None = None) -> str:
        payload: dict = {
            "id": completion_id,
            "object": "chat.completion.chunk",
            "created": created,
            "model": model_id,
            "choices": [{"index": 0, "delta": delta, "finish_reason": finish}],
        }
        if usage:
            payload["usage"] = usage
        return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"

    async def events() -> AsyncIterator[str]:
        async for event in ChatService.stream(prepared, body.temperature):
            if event.type == "meta":
                yield chunk({"role": "assistant", "content": ""})
            elif event.type == "delta":
                yield chunk({"content": event.content})
            elif event.type == "error":
                error = {"error": {"message": event.error, "type": "upstream_error"}}
                yield f"data: {json.dumps(error)}\n\n"
                return
            else:
                u = event.usage
                usage = (
                    {
                        "prompt_tokens": u.prompt_tokens,
                        "completion_tokens": u.completion_tokens,
                        "total_tokens": u.total_tokens,
                    }
                    if u
                    else None
                )
                yield chunk({}, "stop", usage)
        yield "data: [DONE]\n\n"

    return sse_response(events())
