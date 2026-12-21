import uuid
from collections.abc import AsyncIterator
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Response, status
from fastapi.responses import StreamingResponse

from workbook.core.http import DbSession, sse, sse_response
from workbook.infrastructure.llm.base import ProviderError, PullProgress
from workbook.modules.identity.deps import Principal, require
from workbook.modules.identity.permissions import Permission
from workbook.modules.providers.schemas import (
    ModelIn,
    ModelOut,
    ModelPatch,
    ProviderIn,
    ProviderKindOut,
    ProviderOut,
    ProviderPatch,
    PullIn,
    TestResult,
    kinds_out,
)
from workbook.modules.providers.service import ProviderService

router = APIRouter(prefix="/api", tags=["providers"])

ViewProviders = Annotated[Principal, require(Permission.VIEW_PROVIDERS)]
ManageProviders = Annotated[Principal, require(Permission.MANAGE_PROVIDERS)]


@router.get("/provider-kinds")
async def provider_kinds(_: ViewProviders) -> list[ProviderKindOut]:
    return kinds_out()


@router.get("/providers")
async def list_providers(_: ViewProviders, session: DbSession) -> list[ProviderOut]:
    return await ProviderService(session).list()


@router.post("/providers", status_code=status.HTTP_201_CREATED)
async def create_provider(body: ProviderIn, principal: ManageProviders, session: DbSession) -> ProviderOut:
    return await ProviderService(session).create(body.name, body.kind, body.base_url, body.api_key, principal.actor)


@router.patch("/providers/{provider_id}")
async def update_provider(
    provider_id: uuid.UUID, body: ProviderPatch, principal: ManageProviders, session: DbSession
) -> ProviderOut:
    return await ProviderService(session).update(
        provider_id, principal.actor, name=body.name, base_url=body.base_url, api_key=body.api_key
    )


@router.delete("/providers/{provider_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_provider(provider_id: uuid.UUID, principal: ManageProviders, session: DbSession) -> Response:
    await ProviderService(session).delete(provider_id, principal.actor)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/providers/{provider_id}/test")
async def test_provider(provider_id: uuid.UUID, _: ManageProviders, session: DbSession) -> TestResult:
    ok, message = await ProviderService(session).test(provider_id)
    return TestResult(ok=ok, message=message)


@router.get("/providers/{provider_id}/remote-models")
async def remote_models(provider_id: uuid.UUID, _: ManageProviders, session: DbSession) -> list[dict]:
    return [{"name": n} for n in await ProviderService(session).remote_models(provider_id)]


@router.post("/providers/{provider_id}/pull")
async def pull_model(
    provider_id: uuid.UUID, body: PullIn, principal: ManageProviders, session: DbSession
) -> StreamingResponse:
    """Download a model into the running server (no restart). Streams progress as SSE."""
    stream = await ProviderService(session).pull(provider_id, body.name, body.type, body.label, principal.actor)

    async def events() -> AsyncIterator[str]:
        model = None
        try:
            async for item in stream:
                if isinstance(item, PullProgress):
                    yield sse(
                        {"type": "progress", "status": item.status, "completed": item.completed, "total": item.total}
                    )
                else:
                    model = item.model_dump(mode="json")
        except ProviderError as exc:
            yield sse({"type": "error", "message": str(exc)})
            return
        yield sse({"type": "done", "model": model})

    return sse_response(events())


@router.delete("/providers/{provider_id}/local-models", status_code=status.HTTP_204_NO_CONTENT)
async def delete_local_model(
    provider_id: uuid.UUID,
    name: Annotated[str, Query(min_length=1, max_length=200)],
    principal: ManageProviders,
    session: DbSession,
) -> Response:
    await ProviderService(session).delete_local(provider_id, name, principal.actor)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/models")
async def list_models(
    _: ViewProviders, session: DbSession, type: Literal["chat", "embedding", "rerank"] | None = None
) -> list[ModelOut]:
    return await ProviderService(session).list_models(type)


@router.post("/models", status_code=status.HTTP_201_CREATED)
async def add_model(body: ModelIn, principal: ManageProviders, session: DbSession) -> ModelOut:
    return await ProviderService(session).add_model(body.provider_id, body.name, body.label, body.type, principal.actor)


@router.patch("/models/{model_id}")
async def rename_model(model_id: uuid.UUID, body: ModelPatch, _: ManageProviders, session: DbSession) -> ModelOut:
    return await ProviderService(session).rename_model(model_id, body.label)


@router.delete("/models/{model_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_model(model_id: uuid.UUID, principal: ManageProviders, session: DbSession) -> Response:
    await ProviderService(session).delete_model(model_id, principal.actor)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
