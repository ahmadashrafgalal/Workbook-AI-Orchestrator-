import uuid
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Response, status
from fastapi.responses import StreamingResponse

from workbook.core.http import DbSession, sse, sse_response
from workbook.modules.agents.service import AgentService
from workbook.modules.chat.schemas import ChatIn, ConversationOut, MessageOut
from workbook.modules.chat.service import ChatService, PreparedChat
from workbook.modules.identity.deps import Principal, require
from workbook.modules.identity.permissions import Permission

router = APIRouter(prefix="/api", tags=["chat"])

UseAgents = Annotated[Principal, require(Permission.USE_AGENTS)]


def _scope(principal: Principal) -> uuid.UUID | None:
    """Agent managers see every conversation; everyone else sees their own."""
    return None if principal.can(Permission.MANAGE_AGENTS) else principal.user.id


async def chat_sse(prepared: PreparedChat) -> AsyncIterator[str]:
    """SSE wire format shared by the playground and the public /v1/chat endpoint."""
    async for event in ChatService.stream(prepared):
        if event.type == "meta":
            yield sse(
                {
                    "type": "meta",
                    "conversation_id": str(prepared.conversation_id),
                    "citations": [c.model_dump(mode="json") for c in prepared.citations],
                }
            )
        elif event.type == "delta":
            yield sse({"type": "delta", "content": event.content})
        elif event.type == "error":
            yield sse({"type": "error", "message": event.error})
        else:
            usage = event.usage
            yield sse(
                {
                    "type": "done",
                    "message_id": str(event.message_id),
                    "usage": {
                        "prompt_tokens": usage.prompt_tokens if usage else 0,
                        "completion_tokens": usage.completion_tokens if usage else 0,
                    },
                }
            )


@router.post("/agents/{agent_id}/chat")
async def playground_chat(
    agent_id: uuid.UUID, body: ChatIn, principal: UseAgents, session: DbSession
) -> StreamingResponse:
    agent = await AgentService(session).get(agent_id)
    prepared = await ChatService(session).prepare(
        agent, body.message, conversation_id=body.conversation_id, user_id=principal.user.id
    )
    return sse_response(chat_sse(prepared))


@router.get("/agents/{agent_id}/conversations")
async def list_conversations(agent_id: uuid.UUID, principal: UseAgents, session: DbSession) -> list[ConversationOut]:
    return await ChatService(session).list_conversations(agent_id, user_id=_scope(principal))


@router.get("/conversations/{conversation_id}/messages")
async def list_messages(conversation_id: uuid.UUID, principal: UseAgents, session: DbSession) -> list[MessageOut]:
    return await ChatService(session).messages(conversation_id, user_id=_scope(principal))


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(conversation_id: uuid.UUID, principal: UseAgents, session: DbSession) -> Response:
    await ChatService(session).delete_conversation(conversation_id, user_id=_scope(principal))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
