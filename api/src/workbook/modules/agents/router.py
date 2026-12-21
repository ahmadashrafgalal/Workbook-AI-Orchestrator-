import uuid
from typing import Annotated

from fastapi import APIRouter, Response, status

from workbook.core.http import DbSession
from workbook.modules.agents.schemas import AgentIn, AgentOut, AgentPatch
from workbook.modules.agents.service import AgentService
from workbook.modules.identity.deps import Principal, require
from workbook.modules.identity.permissions import Permission

router = APIRouter(prefix="/api/agents", tags=["agents"])

UseAgents = Annotated[Principal, require(Permission.USE_AGENTS)]
ManageAgents = Annotated[Principal, require(Permission.MANAGE_AGENTS)]


@router.get("")
async def list_agents(_: UseAgents, session: DbSession) -> list[AgentOut]:
    return await AgentService(session).list()


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_agent(body: AgentIn, principal: ManageAgents, session: DbSession) -> AgentOut:
    return await AgentService(session).create(body, principal.actor)


@router.get("/{agent_id}")
async def get_agent(agent_id: uuid.UUID, _: UseAgents, session: DbSession) -> AgentOut:
    return await AgentService(session).get_out(agent_id)


@router.patch("/{agent_id}")
async def update_agent(agent_id: uuid.UUID, body: AgentPatch, _: ManageAgents, session: DbSession) -> AgentOut:
    return await AgentService(session).update(agent_id, body)


@router.delete("/{agent_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_agent(agent_id: uuid.UUID, principal: ManageAgents, session: DbSession) -> Response:
    await AgentService(session).delete(agent_id, principal.actor)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
