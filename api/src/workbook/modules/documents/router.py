"""Console API of document projects."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Form, Query, Response, UploadFile, status

from workbook.core.config import get_settings
from workbook.core.errors import PayloadTooLarge, ValidationFailed
from workbook.core.http import DbSession
from workbook.modules.apikeys.service import ApiKeyCreatedOut, ApiKeyIn, ApiKeyOut
from workbook.modules.documents.analysis import AnalysisService
from workbook.modules.documents.keys import DocKeyService
from workbook.modules.documents.schemas import (
    FieldIn,
    FieldOut,
    FieldPatch,
    FileOut,
    FilesPatch,
    LabelOut,
    LabelsIn,
    ModelOut,
    ProjectIn,
    ProjectKind,
    ProjectOut,
    ProjectPatch,
    ReadinessOut,
    ReviewIn,
    RunDetailOut,
    RunOptions,
    RunOut,
    Split,
    TrainIn,
    TypeIn,
    TypeOut,
    TypePatch,
)
from workbook.modules.documents.service import DocumentService, UploadedFile
from workbook.modules.documents.training import TrainingService
from workbook.modules.identity.deps import Principal, require
from workbook.modules.identity.permissions import Permission

router = APIRouter(prefix="/api/documents", tags=["documents"])

Manage = Annotated[Principal, require(Permission.MANAGE_DOCUMENTS)]
ManageKeys = Annotated[Principal, require(Permission.MANAGE_API_KEYS)]
MAX_FILES_PER_UPLOAD = 20


async def read_upload(file: UploadFile) -> UploadedFile:
    limit = get_settings().max_upload_mb
    data = await file.read(limit * 1024 * 1024 + 1)  # one byte past the limit detects oversize files
    if len(data) > limit * 1024 * 1024:
        raise PayloadTooLarge(f"{file.filename} is larger than {limit} MB")
    return UploadedFile(file.filename or "file", data)


# ---------- projects ----------


@router.get("/projects")
async def list_projects(_: Manage, session: DbSession, kind: ProjectKind | None = None) -> list[ProjectOut]:
    return await DocumentService(session).list(kind)


@router.post("/projects", status_code=status.HTTP_201_CREATED)
async def create_project(body: ProjectIn, principal: Manage, session: DbSession) -> ProjectOut:
    return await DocumentService(session).create(body, principal.actor)


@router.get("/projects/{project_id}")
async def get_project(project_id: uuid.UUID, _: Manage, session: DbSession) -> ProjectOut:
    return await DocumentService(session).get_out(project_id)


@router.patch("/projects/{project_id}")
async def update_project(
    project_id: uuid.UUID, body: ProjectPatch, principal: Manage, session: DbSession
) -> ProjectOut:
    return await DocumentService(session).update(project_id, body, principal.actor)


@router.delete("/projects/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(project_id: uuid.UUID, principal: Manage, session: DbSession) -> Response:
    await DocumentService(session).delete(project_id, principal.actor)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------- types ----------


@router.get("/projects/{project_id}/types")
async def list_types(project_id: uuid.UUID, _: Manage, session: DbSession) -> list[TypeOut]:
    return [TypeOut.model_validate(t) for t in await DocumentService(session).list_types(project_id)]


@router.post("/projects/{project_id}/types", status_code=status.HTTP_201_CREATED)
async def add_type(project_id: uuid.UUID, body: TypeIn, _: Manage, session: DbSession) -> TypeOut:
    return TypeOut.model_validate(await DocumentService(session).add_type(project_id, body))


@router.patch("/projects/{project_id}/types/{type_id}")
async def update_type(
    project_id: uuid.UUID, type_id: uuid.UUID, body: TypePatch, principal: Manage, session: DbSession
) -> TypeOut:
    return TypeOut.model_validate(
        await DocumentService(session).update_type(project_id, type_id, body, principal.actor)
    )


@router.delete("/projects/{project_id}/types/{type_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_type(project_id: uuid.UUID, type_id: uuid.UUID, _: Manage, session: DbSession) -> Response:
    await DocumentService(session).delete_type(project_id, type_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------- fields ----------


@router.get("/projects/{project_id}/fields")
async def list_fields(project_id: uuid.UUID, _: Manage, session: DbSession) -> list[FieldOut]:
    return [FieldOut.model_validate(f) for f in await DocumentService(session).list_fields(project_id)]


@router.post("/projects/{project_id}/fields", status_code=status.HTTP_201_CREATED)
async def add_field(project_id: uuid.UUID, body: FieldIn, _: Manage, session: DbSession) -> FieldOut:
    return FieldOut.model_validate(await DocumentService(session).add_field(project_id, body))


@router.patch("/projects/{project_id}/fields/{field_id}")
async def update_field(
    project_id: uuid.UUID, field_id: uuid.UUID, body: FieldPatch, _: Manage, session: DbSession
) -> FieldOut:
    return FieldOut.model_validate(await DocumentService(session).update_field(project_id, field_id, body))


@router.delete("/projects/{project_id}/fields/{field_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_field(project_id: uuid.UUID, field_id: uuid.UUID, _: Manage, session: DbSession) -> Response:
    await DocumentService(session).delete_field(project_id, field_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------- files and labels ----------


@router.get("/projects/{project_id}/files")
async def list_files(project_id: uuid.UUID, _: Manage, session: DbSession) -> list[FileOut]:
    return await DocumentService(session).list_files(project_id)


@router.post("/projects/{project_id}/files", status_code=status.HTTP_201_CREATED)
async def upload_files(
    project_id: uuid.UUID,
    files: list[UploadFile],
    principal: Manage,
    session: DbSession,
    doc_type_id: Annotated[uuid.UUID | None, Form()] = None,
) -> list[FileOut]:
    if len(files) > MAX_FILES_PER_UPLOAD:
        raise ValidationFailed(f"Upload at most {MAX_FILES_PER_UPLOAD} files at a time")
    uploads = [await read_upload(f) for f in files]
    return await DocumentService(session).upload(project_id, uploads, doc_type_id, principal.actor)


@router.patch("/projects/{project_id}/files")
async def update_files(project_id: uuid.UUID, body: FilesPatch, _: Manage, session: DbSession) -> list[FileOut]:
    service = DocumentService(session)
    await service.update_files(project_id, body)
    return await service.list_files(project_id)


@router.delete("/projects/{project_id}/files/{file_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_file(project_id: uuid.UUID, file_id: uuid.UUID, principal: Manage, session: DbSession) -> Response:
    await DocumentService(session).delete_file(project_id, file_id, principal.actor)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/projects/{project_id}/files/{file_id}/pages/{page}/image", response_class=Response)
async def page_image(
    project_id: uuid.UUID,
    file_id: uuid.UUID,
    page: int,
    _: Manage,
    session: DbSession,
    thumbnail: Annotated[int | None, Query(ge=32, le=800)] = None,
) -> Response:
    image = await DocumentService(session).image(project_id, file_id, page, thumbnail)
    return Response(image.data, media_type=image.content_type, headers={"Cache-Control": "private, no-store"})


@router.get("/projects/{project_id}/files/{file_id}/pages/{page}/words")
async def page_words(
    project_id: uuid.UUID, file_id: uuid.UUID, page: int, _: Manage, session: DbSession
) -> dict | None:
    return await DocumentService(session).words(project_id, file_id, page)


@router.post("/projects/{project_id}/files/{file_id}/read", status_code=status.HTTP_202_ACCEPTED)
async def read_file(project_id: uuid.UUID, file_id: uuid.UUID, _: Manage, session: DbSession) -> dict:
    await DocumentService(session).queue_read(project_id, file_id)
    return {"status": "queued"}


@router.get("/projects/{project_id}/files/{file_id}/labels")
async def get_labels(project_id: uuid.UUID, file_id: uuid.UUID, _: Manage, session: DbSession) -> list[LabelOut]:
    return [LabelOut.model_validate(x) for x in await DocumentService(session).labels(project_id, file_id)]


@router.put("/projects/{project_id}/files/{file_id}/labels")
async def save_labels(
    project_id: uuid.UUID, file_id: uuid.UUID, body: LabelsIn, _: Manage, session: DbSession
) -> list[LabelOut]:
    saved = await DocumentService(session).save_labels(project_id, file_id, body.labels)
    return [LabelOut.model_validate(x) for x in saved]


# ---------- training and models ----------


@router.get("/projects/{project_id}/readiness")
async def readiness(project_id: uuid.UUID, _: Manage, session: DbSession) -> ReadinessOut:
    return await TrainingService(session).readiness(project_id)


@router.get("/models")
async def list_models(_: Manage, session: DbSession, project_id: uuid.UUID | None = None) -> list[ModelOut]:
    return await TrainingService(session).list(project_id)


@router.post("/projects/{project_id}/models", status_code=status.HTTP_202_ACCEPTED)
async def train(project_id: uuid.UUID, body: TrainIn, principal: Manage, session: DbSession) -> ModelOut:
    return await TrainingService(session).start(project_id, body, principal.actor)


@router.post("/models/{model_id}/activate")
async def activate_model(model_id: uuid.UUID, principal: Manage, session: DbSession) -> ModelOut:
    return await TrainingService(session).activate(model_id, principal.actor)


@router.delete("/models/{model_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_model(model_id: uuid.UUID, principal: Manage, session: DbSession) -> Response:
    await TrainingService(session).delete(model_id, principal.actor)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------- test and review ----------


@router.post("/models/{model_id}/runs", status_code=status.HTTP_202_ACCEPTED)
async def start_run(
    model_id: uuid.UUID,
    file: UploadFile,
    _: Manage,
    session: DbSession,
    workflow: Annotated[bool, Form()] = False,
    expected_type: Annotated[str | None, Form(max_length=64)] = None,
    pages: Annotated[str | None, Form(max_length=200)] = None,
    split: Annotated[Split, Form()] = "none",
) -> RunDetailOut:
    """Test a model. With `workflow`, a classification continues to the linked extraction project."""
    model = await TrainingService(session).get(model_id)
    project = await DocumentService(session).get(model.project_id)
    kind = "extract" if project.kind == "extraction" else "workflow" if workflow else "classify"
    service = AnalysisService(session)
    run = await service.start(
        kind,
        model,
        await read_upload(file),
        RunOptions(expected_type=expected_type, pages=pages, split=split),
        source="studio",
    )
    return await service.detail(run.id, run.project_id)


@router.get("/projects/{project_id}/runs")
async def list_runs(
    project_id: uuid.UUID,
    _: Manage,
    session: DbSession,
    status: Literal["queued", "running", "succeeded", "rejected", "needs_review", "failed"] | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[RunOut]:
    return await AnalysisService(session).list(project_id, status, limit)


@router.get("/projects/{project_id}/runs/{run_id}")
async def get_run(project_id: uuid.UUID, run_id: uuid.UUID, _: Manage, session: DbSession) -> RunDetailOut:
    return await AnalysisService(session).detail(run_id, project_id)


@router.post("/projects/{project_id}/runs/{run_id}/review")
async def review_run(
    project_id: uuid.UUID, run_id: uuid.UUID, body: ReviewIn, principal: Manage, session: DbSession
) -> RunDetailOut:
    service = AnalysisService(session)
    await service.review(run_id, project_id, body.doc_type, principal.actor)
    return await service.detail(run_id, project_id)


@router.delete("/projects/{project_id}/runs/{run_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_run(project_id: uuid.UUID, run_id: uuid.UUID, _: Manage, session: DbSession) -> Response:
    await AnalysisService(session).delete(run_id, project_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------- API keys ----------


@router.get("/projects/{project_id}/keys")
async def list_keys(project_id: uuid.UUID, _: ManageKeys, session: DbSession) -> list[ApiKeyOut]:
    return await DocKeyService(session).list(project_id)


@router.post("/projects/{project_id}/keys", status_code=status.HTTP_201_CREATED)
async def create_key(
    project_id: uuid.UUID, body: ApiKeyIn, principal: ManageKeys, session: DbSession
) -> ApiKeyCreatedOut:
    return await DocKeyService(session).create(project_id, body, principal.actor)


@router.delete("/projects/{project_id}/keys/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_key(project_id: uuid.UUID, key_id: uuid.UUID, principal: ManageKeys, session: DbSession) -> Response:
    await DocKeyService(session).revoke(project_id, key_id, principal.actor)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
