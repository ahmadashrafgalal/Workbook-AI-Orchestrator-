import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query

from workbook.core.http import DbSession
from workbook.core.schemas import Out
from workbook.modules.audit.service import AuditService
from workbook.modules.identity.deps import Principal, require
from workbook.modules.identity.permissions import Permission

router = APIRouter(prefix="/api/audit", tags=["audit"])


class AuditEventOut(Out):
    id: uuid.UUID
    created_at: datetime
    actor_id: uuid.UUID | None
    actor_label: str
    action: str
    target_type: str | None
    target_id: str | None
    ip_address: str | None
    details: dict


@router.get("")
async def list_events(
    _: Annotated[Principal, require(Permission.VIEW_AUDIT)],
    session: DbSession,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
    action: str | None = None,
) -> list[AuditEventOut]:
    events = await AuditService(session).list(limit=limit, offset=offset, action=action)
    return [AuditEventOut.model_validate(e) for e in events]
