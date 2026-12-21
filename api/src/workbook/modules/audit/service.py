from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from workbook.modules.audit.models import AuditEvent


@dataclass(frozen=True)
class Actor:
    """Who performed an action, and from where."""

    user_id: uuid.UUID | None
    label: str
    ip_address: str | None = None


SYSTEM = Actor(user_id=None, label="system")


class AuditService:
    """Adds audit events to the caller's unit of work, so they commit (or roll back) with the action."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def record(
        self,
        actor: Actor,
        action: str,
        *,
        target_type: str | None = None,
        target_id: object | None = None,
        **details: object,
    ) -> None:
        self.session.add(
            AuditEvent(
                actor_id=actor.user_id,
                actor_label=actor.label,
                action=action,
                target_type=target_type,
                target_id=str(target_id) if target_id is not None else None,
                ip_address=actor.ip_address,
                details={k: v for k, v in details.items() if v is not None},
            )
        )

    async def list(self, *, limit: int = 100, offset: int = 0, action: str | None = None) -> list[AuditEvent]:
        query = select(AuditEvent).order_by(AuditEvent.created_at.desc()).limit(limit).offset(offset)
        if action:
            query = query.where(AuditEvent.action == action)
        return list(await self.session.scalars(query))
