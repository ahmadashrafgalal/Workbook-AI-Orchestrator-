import uuid
from typing import Annotated

from fastapi import APIRouter, Response, UploadFile, status

from workbook.core.config import get_settings
from workbook.core.errors import PayloadTooLarge, ValidationFailed
from workbook.core.http import DbSession
from workbook.modules.identity.deps import Principal, require
from workbook.modules.identity.permissions import Permission
from workbook.modules.knowledge.schemas import (
    DocumentOut,
    KnowledgeIn,
    KnowledgeOut,
    KnowledgePatch,
    SearchIn,
    SearchOut,
)
from workbook.modules.knowledge.service import KnowledgeService, UploadedFile

router = APIRouter(prefix="/api/knowledge", tags=["knowledge"])

ViewKnowledge = Annotated[Principal, require(Permission.VIEW_KNOWLEDGE)]
ManageKnowledge = Annotated[Principal, require(Permission.MANAGE_KNOWLEDGE)]
MAX_FILES_PER_UPLOAD = 20


@router.get("")
async def list_knowledge(_: ViewKnowledge, session: DbSession) -> list[KnowledgeOut]:
    return await KnowledgeService(session).list()


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_knowledge(body: KnowledgeIn, principal: ManageKnowledge, session: DbSession) -> KnowledgeOut:
    return await KnowledgeService(session).create(
        body.name, body.description, body.embedding_model_id, body.chunk_size, body.chunk_overlap, principal.actor
    )


@router.get("/{kb_id}")
async def get_knowledge(kb_id: uuid.UUID, _: ViewKnowledge, session: DbSession) -> KnowledgeOut:
    return await KnowledgeService(session).get_out(kb_id)


@router.patch("/{kb_id}")
async def update_knowledge(
    kb_id: uuid.UUID, body: KnowledgePatch, _: ManageKnowledge, session: DbSession
) -> KnowledgeOut:
    return await KnowledgeService(session).update(kb_id, body.name, body.description)


@router.delete("/{kb_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_knowledge(kb_id: uuid.UUID, principal: ManageKnowledge, session: DbSession) -> Response:
    await KnowledgeService(session).delete(kb_id, principal.actor)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{kb_id}/documents")
async def list_documents(kb_id: uuid.UUID, _: ViewKnowledge, session: DbSession) -> list[DocumentOut]:
    return await KnowledgeService(session).list_documents(kb_id)


@router.post("/{kb_id}/documents", status_code=status.HTTP_201_CREATED)
async def upload_documents(
    kb_id: uuid.UUID, files: list[UploadFile], principal: ManageKnowledge, session: DbSession
) -> list[DocumentOut]:
    if len(files) > MAX_FILES_PER_UPLOAD:
        raise ValidationFailed(f"Upload at most {MAX_FILES_PER_UPLOAD} files at a time")
    max_bytes = get_settings().max_upload_mb * 1024 * 1024
    uploaded = []
    for f in files:
        data = await f.read(max_bytes + 1)  # read one byte past the limit to detect oversize files
        if len(data) > max_bytes:
            raise PayloadTooLarge(f"{f.filename} is larger than {get_settings().max_upload_mb} MB")
        uploaded.append(UploadedFile(f.filename or "file", data))
    return await KnowledgeService(session).upload(kb_id, uploaded, principal.actor)


@router.post("/{kb_id}/documents/{doc_id}/reindex")
async def reindex_document(kb_id: uuid.UUID, doc_id: uuid.UUID, _: ManageKnowledge, session: DbSession) -> DocumentOut:
    return await KnowledgeService(session).reindex(kb_id, doc_id)


@router.delete("/{kb_id}/documents/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    kb_id: uuid.UUID, doc_id: uuid.UUID, principal: ManageKnowledge, session: DbSession
) -> Response:
    await KnowledgeService(session).delete_document(kb_id, doc_id, principal.actor)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{kb_id}/reindex")
async def reindex_knowledge_base(kb_id: uuid.UUID, principal: ManageKnowledge, session: DbSession) -> dict:
    return {"queued": await KnowledgeService(session).reindex_all(kb_id, principal.actor)}


@router.post("/{kb_id}/search")
async def search(kb_id: uuid.UUID, body: SearchIn, _: ViewKnowledge, session: DbSession) -> SearchOut:
    return await KnowledgeService(session).search_one(kb_id, body)
