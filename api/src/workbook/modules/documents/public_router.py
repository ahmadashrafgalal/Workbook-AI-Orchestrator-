"""Public document API, shaped like Azure's: start an analysis, get 202 and an operation id, ask for the result."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Query, Request, Response, UploadFile, status

from workbook.core.config import get_settings
from workbook.core.errors import NotFound, Unauthorized
from workbook.core.http import DbSession
from workbook.core.ratelimit import get_rate_limiter
from workbook.modules.documents.analysis import OPEN, AnalysisService, response_body
from workbook.modules.documents.keys import DocKeyService
from workbook.modules.documents.models import DocProject, DocRun
from workbook.modules.documents.router import read_upload
from workbook.modules.documents.schemas import RunOptions, Split
from workbook.modules.identity.deps import bearer_token

router = APIRouter(prefix="/v1/documents", tags=["public"])


async def key_project(request: Request, session: DbSession) -> DocProject:
    secret = bearer_token(request)
    if not secret:
        raise Unauthorized("Missing API key. Send 'Authorization: Bearer wbd-…'")
    key, project = await DocKeyService(session).authenticate(secret)
    await get_rate_limiter().hit(f"dockey:{key.id}", get_settings().public_api_rate_limit, 60)
    return project


Project = Annotated[DocProject, Depends(key_project)]
ExpectedType = Annotated[str | None, Form(max_length=64)]
Pages = Annotated[str | None, Form(max_length=200)]


def _accepted(run: DocRun, response: Response) -> dict:
    location = f"/v1/documents/results/{run.id}"
    response.headers["Operation-Location"] = location
    response.headers["Retry-After"] = "2"
    return {"operation_id": str(run.id), "status": run.status, "result_url": location}


@router.post("/models/{model_id}:analyze", status_code=status.HTTP_202_ACCEPTED)
async def analyze_with_model(
    model_id: str,
    file: UploadFile,
    project: Project,
    session: DbSession,
    response: Response,
    version: Annotated[int | None, Query(ge=1)] = None,
    expected_type: ExpectedType = None,
    pages: Pages = None,
    split: Annotated[Split, Form()] = "none",
) -> dict:
    """Run one trained model: a classifier only classifies, an extraction model only extracts."""
    service = AnalysisService(session)
    model = await service.pick_model(project.id, model_id, version)
    run = await service.start(
        "classify" if project.kind == "classification" else "extract",
        model,
        await read_upload(file),
        RunOptions(expected_type=expected_type, pages=pages, split=split),
        source="api",
    )
    return _accepted(run, response)


@router.post("/workflows/{workflow}:analyze", status_code=status.HTTP_202_ACCEPTED)
async def analyze_with_workflow(
    workflow: str,
    file: UploadFile,
    project: Project,
    session: DbSession,
    response: Response,
    expected_type: ExpectedType = None,
    pages: Pages = None,
) -> dict:
    """Classify, stop if the type is wrong or uncertain, otherwise extract with the model linked to the type."""
    if project.slug != workflow or project.kind != "classification":
        raise NotFound("Workflow")
    service = AnalysisService(session)
    model = await service.pick_model(project.id)
    run = await service.start(
        "workflow",
        model,
        await read_upload(file),
        RunOptions(expected_type=expected_type, pages=pages),
        source="api",
    )
    return _accepted(run, response)


@router.get("/results/{operation_id}")
async def get_result(operation_id: uuid.UUID, project: Project, session: DbSession, response: Response) -> dict:
    run = await AnalysisService(session).get(operation_id, project.id)
    response.headers["Cache-Control"] = "no-store"
    if run.status in OPEN:
        response.headers["Retry-After"] = "2"
    return response_body(run)
