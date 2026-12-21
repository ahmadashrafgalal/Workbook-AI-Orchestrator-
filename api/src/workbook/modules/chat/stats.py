"""Workspace overview numbers and usage over time."""

from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter
from sqlalchemy import Date, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from workbook.core.db import utcnow
from workbook.core.http import DbSession
from workbook.modules.agents.models import Agent
from workbook.modules.chat.models import Conversation, Message
from workbook.modules.identity.deps import Principal, require
from workbook.modules.identity.permissions import Permission
from workbook.modules.knowledge.models import Document, KnowledgeBase
from workbook.modules.providers.models import AIModel

router = APIRouter(prefix="/api", tags=["overview"])


@router.get("/stats")
async def stats(_: Annotated[Principal, require(Permission.USE_AGENTS)], session: DbSession) -> dict:
    return await workspace_stats(session)


async def workspace_stats(session: AsyncSession) -> dict:
    """Counts for the overview page plus 7-day assistant usage."""

    async def count(model, *where) -> int:
        return await session.scalar(select(func.count()).select_from(model).where(*where)) or 0

    since = utcnow() - timedelta(days=7)
    day = cast(Message.created_at, Date)
    usage_rows = await session.execute(
        select(
            day.label("day"),
            func.count().label("messages"),
            func.coalesce(func.sum(Message.prompt_tokens + Message.completion_tokens), 0).label("tokens"),
        )
        .where(Message.role == "assistant", Message.created_at >= since)
        .group_by(day)
        .order_by(day)
    )
    return {
        "agents": await count(Agent),
        "knowledge_bases": await count(KnowledgeBase),
        "documents": await count(Document),
        "chat_models": await count(AIModel, AIModel.type == "chat"),
        "embedding_models": await count(AIModel, AIModel.type == "embedding"),
        "conversations": await count(Conversation),
        "api_conversations_7d": await count(
            Conversation, Conversation.source == "api", Conversation.created_at >= since
        ),
        "usage_7d": [{"day": r.day.isoformat(), "messages": r.messages, "tokens": int(r.tokens)} for r in usage_rows],
    }
