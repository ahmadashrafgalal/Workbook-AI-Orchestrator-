import uuid
from typing import Annotated

from fastapi import APIRouter, Response, status

from workbook.core.http import DbSession
from workbook.modules.apikeys.service import ApiKeyCreatedOut, ApiKeyIn, ApiKeyOut, ApiKeyService
from workbook.modules.identity.deps import Principal, require
from workbook.modules.identity.permissions import Permission

router = APIRouter(prefix="/api/agents/{agent_id}/keys", tags=["api-keys"])

ManageKeys = Annotated[Principal, require(Permission.MANAGE_API_KEYS)]


@router.get("")
async def list_keys(agent_id: uuid.UUID, _: ManageKeys, session: DbSession) -> list[ApiKeyOut]:
    return await ApiKeyService(session).list(agent_id)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_key(
    agent_id: uuid.UUID, body: ApiKeyIn, principal: ManageKeys, session: DbSession
) -> ApiKeyCreatedOut:
    return await ApiKeyService(session).create(agent_id, body.name, body.expires_in_days, principal.actor)


@router.delete("/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_key(agent_id: uuid.UUID, key_id: uuid.UUID, principal: ManageKeys, session: DbSession) -> Response:
    await ApiKeyService(session).revoke(agent_id, key_id, principal.actor)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
