"""API keys of document projects. A key opens one project and nothing else."""

import uuid
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from workbook.core.db import utcnow
from workbook.core.errors import NotFound, Unauthorized
from workbook.core.security import generate_token, hash_token
from workbook.modules.apikeys.service import ApiKeyCreatedOut, ApiKeyIn, ApiKeyOut
from workbook.modules.audit.service import Actor, AuditService
from workbook.modules.documents.models import DocApiKey, DocProject
from workbook.modules.documents.service import DocumentService

KEY_PREFIX = "wbd-"


class DocKeyService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.audit = AuditService(session)

    async def list(self, project_id: uuid.UUID) -> list[ApiKeyOut]:
        await DocumentService(self.session).get(project_id)
        keys = await self.session.scalars(
            select(DocApiKey)
            .where(DocApiKey.project_id == project_id, DocApiKey.revoked_at.is_(None))
            .order_by(DocApiKey.created_at.desc())
        )
        return [ApiKeyOut.model_validate(k) for k in keys]

    async def create(self, project_id: uuid.UUID, data: ApiKeyIn, actor: Actor) -> ApiKeyCreatedOut:
        await DocumentService(self.session).get(project_id)
        secret = generate_token(KEY_PREFIX)
        key = DocApiKey(
            project_id=project_id,
            name=data.name,
            prefix=secret[:10],
            key_hash=hash_token(secret),
            created_by=actor.user_id,
            expires_at=utcnow() + timedelta(days=data.expires_in_days) if data.expires_in_days else None,
        )
        self.session.add(key)
        await self.session.flush()
        self.audit.record(
            actor, "api_key.created", target_type="api_key", target_id=key.id, document_project_id=str(project_id)
        )
        await self.session.commit()
        return ApiKeyCreatedOut.model_validate({**ApiKeyOut.model_validate(key).model_dump(), "key": secret})

    async def revoke(self, project_id: uuid.UUID, key_id: uuid.UUID, actor: Actor) -> None:
        key = await self.session.get(DocApiKey, key_id)
        if key is None or key.project_id != project_id or key.revoked_at is not None:
            raise NotFound("API key")
        key.revoked_at = utcnow()
        self.audit.record(
            actor, "api_key.revoked", target_type="api_key", target_id=key.id, document_project_id=str(project_id)
        )
        await self.session.commit()

    async def authenticate(self, secret: str) -> tuple[DocApiKey, DocProject]:
        if not secret.startswith(KEY_PREFIX) or len(secret) > 100:
            raise Unauthorized("Invalid API key")
        key = await self.session.scalar(select(DocApiKey).where(DocApiKey.key_hash == hash_token(secret)))
        now = utcnow()
        if key is None or key.revoked_at is not None or (key.expires_at and key.expires_at <= now):
            raise Unauthorized("Invalid API key")
        project = await self.session.get(DocProject, key.project_id)
        if project is None:
            raise Unauthorized("Invalid API key")
        if key.last_used_at is None or key.last_used_at < now - timedelta(minutes=1):
            await self.session.execute(update(DocApiKey).where(DocApiKey.id == key.id).values(last_used_at=now))
            await self.session.commit()
        return key, project
