from __future__ import annotations

import uuid
from datetime import datetime, timedelta

from pydantic import Field
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from workbook.core.db import utcnow
from workbook.core.errors import NotFound, Unauthorized
from workbook.core.schemas import Entity, Name, Schema
from workbook.core.security import generate_token, hash_token
from workbook.modules.agents.models import Agent
from workbook.modules.apikeys.models import ApiKey
from workbook.modules.audit.service import Actor, AuditService

KEY_PREFIX = "wb-"


class ApiKeyIn(Schema):
    name: Name
    expires_in_days: int | None = Field(default=None, ge=1, le=3650)


class ApiKeyOut(Entity):
    name: str
    prefix: str
    expires_at: datetime | None
    last_used_at: datetime | None


class ApiKeyCreatedOut(ApiKeyOut):
    key: str


class ApiKeyService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.audit = AuditService(session)

    async def list(self, agent_id: uuid.UUID) -> list[ApiKeyOut]:
        keys = await self.session.scalars(
            select(ApiKey)
            .where(ApiKey.agent_id == agent_id, ApiKey.revoked_at.is_(None))
            .order_by(ApiKey.created_at.desc())
        )
        return [ApiKeyOut.model_validate(k) for k in keys]

    async def create(
        self, agent_id: uuid.UUID, name: str, expires_in_days: int | None, actor: Actor
    ) -> ApiKeyCreatedOut:
        if await self.session.get(Agent, agent_id) is None:
            raise NotFound("Agent")
        secret = generate_token(KEY_PREFIX)
        key = ApiKey(
            agent_id=agent_id,
            name=name,
            prefix=secret[:10],
            key_hash=hash_token(secret),
            created_by=actor.user_id,
            expires_at=utcnow() + timedelta(days=expires_in_days) if expires_in_days else None,
        )
        self.session.add(key)
        await self.session.flush()
        self.audit.record(actor, "api_key.created", target_type="api_key", target_id=key.id, agent_id=str(agent_id))
        await self.session.commit()
        return ApiKeyCreatedOut.model_validate({**ApiKeyOut.model_validate(key).model_dump(), "key": secret})

    async def revoke(self, agent_id: uuid.UUID, key_id: uuid.UUID, actor: Actor) -> None:
        key = await self.session.get(ApiKey, key_id)
        if key is None or key.agent_id != agent_id or key.revoked_at is not None:
            raise NotFound("API key")
        key.revoked_at = utcnow()
        self.audit.record(actor, "api_key.revoked", target_type="api_key", target_id=key.id, agent_id=str(agent_id))
        await self.session.commit()

    async def authenticate(self, secret: str) -> tuple[ApiKey, Agent]:
        if not secret.startswith(KEY_PREFIX) or len(secret) > 100:
            raise Unauthorized("Invalid API key")
        key = await self.session.scalar(select(ApiKey).where(ApiKey.key_hash == hash_token(secret)))
        now = utcnow()
        if key is None or key.revoked_at is not None or (key.expires_at and key.expires_at <= now):
            raise Unauthorized("Invalid API key")
        agent = await self.session.get(Agent, key.agent_id)
        if agent is None:
            raise Unauthorized("Invalid API key")
        # Throttle last-used writes to once a minute per key.
        if key.last_used_at is None or key.last_used_at < now - timedelta(minutes=1):
            await self.session.execute(update(ApiKey).where(ApiKey.id == key.id).values(last_used_at=now))
            await self.session.commit()
        return key, agent
