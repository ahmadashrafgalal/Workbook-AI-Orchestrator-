from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from workbook.core.errors import NotFound
from workbook.modules.agents.models import Agent
from workbook.modules.agents.schemas import AgentIn, AgentOut, AgentPatch
from workbook.modules.apikeys.models import ApiKey
from workbook.modules.audit.service import Actor, AuditService
from workbook.modules.knowledge.service import KnowledgeService
from workbook.modules.providers.models import AIModel
from workbook.modules.providers.service import ProviderService


class AgentService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.audit = AuditService(session)

    async def list(self) -> list[AgentOut]:
        keys = (
            select(ApiKey.agent_id, func.count().label("n"))
            .where(ApiKey.revoked_at.is_(None))
            .group_by(ApiKey.agent_id)
            .subquery()
        )
        rows = await self.session.execute(
            select(Agent, func.coalesce(keys.c.n, 0))
            .outerjoin(keys, keys.c.agent_id == Agent.id)
            .order_by(Agent.updated_at.desc())
        )
        return [self._out(agent, n) for agent, n in rows.unique()]

    async def get(self, agent_id: uuid.UUID) -> Agent:
        agent = await self.session.get(Agent, agent_id)
        if agent is None:
            raise NotFound("Agent")
        return agent

    async def get_out(self, agent_id: uuid.UUID) -> AgentOut:
        agent = await self.get(agent_id)
        n = await self.session.scalar(
            select(func.count()).select_from(ApiKey).where(ApiKey.agent_id == agent.id, ApiKey.revoked_at.is_(None))
        )
        return self._out(agent, n or 0)

    async def create(self, body: AgentIn, actor: Actor) -> AgentOut:
        model_id = body.model_id
        if model_id:
            await ProviderService(self.session).get_model(model_id, expected_type="chat")
        else:
            # Default to the first chat model so a new agent works immediately.
            model_id = await self.session.scalar(
                select(AIModel.id).where(AIModel.type == "chat").order_by(AIModel.created_at).limit(1)
            )
        agent = Agent(
            name=body.name,
            description=body.description,
            instructions=body.instructions or "You are a helpful assistant.",
            model_id=model_id,
            temperature=body.temperature,
            max_tokens=body.max_tokens,
            top_k=body.top_k,
            welcome_message=body.welcome_message,
            retrieval_mode=body.retrieval_mode,
            score_threshold=body.score_threshold,
            rerank_model_id=await self._rerank_model(body.rerank_model_id),
            query_rewrite=body.query_rewrite,
            created_by=actor.user_id,
            knowledge_bases=await self._knowledge(body.knowledge_base_ids),
        )
        self.session.add(agent)
        await self.session.flush()
        self.audit.record(actor, "agent.created", target_type="agent", target_id=agent.id, name=agent.name)
        await self.session.commit()
        return await self._reloaded(agent.id)

    async def update(self, agent_id: uuid.UUID, body: AgentPatch) -> AgentOut:
        agent = await self.get(agent_id)
        data = body.model_dump(exclude_unset=True)
        if "model_id" in data:
            model_id = data.pop("model_id")
            if model_id:
                await ProviderService(self.session).get_model(model_id, expected_type="chat")
            agent.model_id = model_id
        if "knowledge_base_ids" in data:
            agent.knowledge_bases = await self._knowledge(data.pop("knowledge_base_ids") or [])
        if "rerank_model_id" in data:
            agent.rerank_model_id = await self._rerank_model(data.pop("rerank_model_id"))
        for nullable in ("max_tokens", "score_threshold"):  # explicit null clears the value
            if nullable in data:
                setattr(agent, nullable, data.pop(nullable))
        for key, value in data.items():
            if value is not None:
                setattr(agent, key, value)
        await self.session.commit()
        return await self._reloaded(agent.id)

    async def delete(self, agent_id: uuid.UUID, actor: Actor) -> None:
        agent = await self.get(agent_id)
        await self.session.delete(agent)
        self.audit.record(actor, "agent.deleted", target_type="agent", target_id=agent_id, name=agent.name)
        await self.session.commit()

    async def _rerank_model(self, model_id: uuid.UUID | None) -> uuid.UUID | None:
        if model_id:
            await ProviderService(self.session).get_model(model_id, expected_type="rerank")
        return model_id

    async def _knowledge(self, ids: list[uuid.UUID]) -> list:
        service = KnowledgeService(self.session)
        return [await service.get(kb_id) for kb_id in dict.fromkeys(ids)]

    async def _reloaded(self, agent_id: uuid.UUID) -> AgentOut:
        self.session.expunge_all()  # pick up relationship changes made through foreign keys
        return await self.get_out(agent_id)

    @staticmethod
    def _out(agent: Agent, api_key_count: int) -> AgentOut:
        return AgentOut(
            id=agent.id,
            created_at=agent.created_at,
            updated_at=agent.updated_at,
            name=agent.name,
            description=agent.description,
            instructions=agent.instructions,
            model_id=agent.model_id,
            model_label=agent.model.label if agent.model else None,
            temperature=agent.temperature,
            max_tokens=agent.max_tokens,
            top_k=agent.top_k,
            welcome_message=agent.welcome_message,
            knowledge_base_ids=[kb.id for kb in agent.knowledge_bases],
            retrieval_mode=agent.retrieval_mode,
            score_threshold=agent.score_threshold,
            rerank_model_id=agent.rerank_model_id,
            rerank_model_label=agent.rerank_model.label if agent.rerank_model else None,
            query_rewrite=agent.query_rewrite,
            api_key_count=api_key_count,
        )
