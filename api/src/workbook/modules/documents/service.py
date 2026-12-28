"""Projects and everything a person prepares in them: types, fields, files and labels."""

from __future__ import annotations

import asyncio
import hashlib
import uuid
from collections import Counter
from dataclasses import dataclass

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from workbook.core.config import get_settings
from workbook.core.errors import Conflict, NotFound, PayloadTooLarge, ReadingModelMissing, ValidationFailed
from workbook.infrastructure.pages import PageError, PageImage, inspect, thumbnail
from workbook.infrastructure.queue import enqueue
from workbook.infrastructure.storage import get_storage
from workbook.modules.audit.service import Actor, AuditService
from workbook.modules.documents.models import DocField, DocFile, DocLabel, DocModel, DocProject, DocRun, DocType
from workbook.modules.documents.reading import cached_read, max_pixels, page_image
from workbook.modules.documents.schemas import (
    FieldIn,
    FieldPatch,
    FileOut,
    FilesPatch,
    Label,
    ProjectIn,
    ProjectOut,
    ProjectPatch,
    TypeIn,
    TypePatch,
)
from workbook.modules.documents.template import ON_STATES
from workbook.modules.providers.models import AIModel
from workbook.modules.providers.service import ProviderService

READ_JOB = "documents.read_file"
MAX_TYPES, MAX_FIELDS, MAX_FILES = 200, 200, 2000
_COLORS = ("#0066ff", "#0f9d6b", "#c2410c", "#7c3aed", "#be123c", "#0e7490", "#a16207", "#4d7c0f", "#9d174d", "#334155")


@dataclass
class UploadedFile:
    filename: str
    data: bytes


def safe_filename(name: str) -> str:
    name = name.replace("\\", "/").rsplit("/", 1)[-1].strip().replace("\x00", "")
    return (name or "file")[:255]


async def store_file(session: AsyncSession, project_id: uuid.UUID, upload: UploadedFile, purpose: str) -> DocFile:
    """Validate and save one file. The caller commits, or deletes `storage_prefix` if it cannot."""
    settings = get_settings()
    filename = safe_filename(upload.filename)
    if len(upload.data) > settings.max_upload_mb * 1024 * 1024:
        raise PayloadTooLarge(f"{filename} is larger than {settings.max_upload_mb} MB")
    try:
        info = await asyncio.to_thread(
            inspect, upload.data, max_pages=settings.document_max_pages, max_pixels=max_pixels()
        )
    except PageError as exc:
        raise ValidationFailed(f"{filename} {exc}") from exc
    file = DocFile(
        id=uuid.uuid4(),
        project_id=project_id,
        purpose=purpose,
        filename=filename,
        content_type=info.content_type,
        size_bytes=len(upload.data),
        sha256=hashlib.sha256(upload.data).hexdigest(),
        pages=info.pages,
    )
    await get_storage().write(f"{file.storage_prefix}/original", upload.data)
    session.add(file)
    return file


class DocumentService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.audit = AuditService(session)

    # ---------- projects ----------

    async def list(self, kind: str | None = None) -> list[ProjectOut]:
        query = select(DocProject).order_by(DocProject.created_at.desc())
        if kind:
            query = query.where(DocProject.kind == kind)
        return await self._outs(list(await self.session.scalars(query)))

    async def get(self, project_id: uuid.UUID, kind: str | None = None) -> DocProject:
        project = await self.session.get(DocProject, project_id)
        if project is None or (kind and project.kind != kind):
            raise NotFound("Document project")
        return project

    async def get_out(self, project_id: uuid.UUID) -> ProjectOut:
        return (await self._outs([await self.get(project_id)]))[0]

    async def create(self, data: ProjectIn, actor: Actor) -> ProjectOut:
        if data.reading_model_id:
            await ProviderService(self.session).get_model(data.reading_model_id, expected_type="ocr")
        elif default := await ProviderService(self.session).default_ocr_model():
            data = data.model_copy(update={"reading_model_id": default.id})
        project = DocProject(**data.model_dump())
        self.session.add(project)
        await self._flush("This API name is already used by another document project")
        self.audit.record(
            actor, "documents.project_created", target_type="document_project", target_id=project.id, kind=project.kind
        )
        await self.session.commit()
        return await self.get_out(project.id)

    async def update(self, project_id: uuid.UUID, data: ProjectPatch, actor: Actor) -> ProjectOut:
        project = await self.get(project_id)
        changes = data.model_dump(exclude_unset=True)
        if changes.get("reading_model_id"):
            await ProviderService(self.session).get_model(changes["reading_model_id"], expected_type="ocr")
        for key, value in changes.items():
            if value is not None or key == "reading_model_id":
                setattr(project, key, value)
        self.audit.record(
            actor,
            "documents.project_updated",
            target_type="document_project",
            target_id=project.id,
            fields=sorted(changes),
        )
        await self.session.commit()
        return await self.get_out(project.id)

    async def delete(self, project_id: uuid.UUID, actor: Actor) -> None:
        project = await self.get(project_id)
        linked = await self.session.scalar(
            select(DocProject.name)
            .join(DocType, DocType.project_id == DocProject.id)
            .where(DocType.extraction_project_id == project.id)
            .limit(1)
        )
        if linked:
            raise Conflict(f"“{linked}” sends documents to this project. Remove that link first.")
        self.audit.record(
            actor,
            "documents.project_deleted",
            target_type="document_project",
            target_id=project.id,
            name=project.name,
        )
        await self.session.delete(project)
        await self.session.commit()
        await get_storage().delete_prefix(f"documents/{project_id}")

    # ---------- document types (classification) ----------

    async def list_types(self, project_id: uuid.UUID) -> list[DocType]:
        await self.get(project_id, "classification")
        return list(
            await self.session.scalars(
                select(DocType).where(DocType.project_id == project_id).order_by(DocType.created_at)
            )
        )

    async def add_type(self, project_id: uuid.UUID, data: TypeIn) -> DocType:
        if len(await self.list_types(project_id)) >= MAX_TYPES:
            raise ValidationFailed(f"A project can have at most {MAX_TYPES} types")
        doc_type = DocType(project_id=project_id, **data.model_dump())
        self.session.add(doc_type)
        await self._flush("This type already exists")
        await self.session.commit()
        return doc_type

    async def update_type(self, project_id: uuid.UUID, type_id: uuid.UUID, data: TypePatch, actor: Actor) -> DocType:
        doc_type = await self._type(project_id, type_id)
        changes = data.model_dump(exclude_unset=True)
        if changes.get("extraction_project_id"):
            await self.get(changes["extraction_project_id"], "extraction")
        for key, value in changes.items():
            if value is not None or key in ("min_confidence", "extraction_project_id"):
                setattr(doc_type, key, value)
        await self._flush("This type already exists")
        if changes.keys() & {"min_confidence", "extraction_project_id"}:
            self.audit.record(
                actor,
                "documents.routing_changed",
                target_type="document_project",
                target_id=project_id,
                document_type=doc_type.name,
                fields=sorted(changes),
            )
        await self.session.commit()
        return doc_type

    async def delete_type(self, project_id: uuid.UUID, type_id: uuid.UUID) -> None:
        await self.session.delete(await self._type(project_id, type_id))
        await self.session.commit()

    async def _type(self, project_id: uuid.UUID, type_id: uuid.UUID) -> DocType:
        doc_type = await self.session.get(DocType, type_id)
        if doc_type is None or doc_type.project_id != project_id:
            raise NotFound("Document type")
        return doc_type

    # ---------- fields (extraction) ----------

    async def list_fields(self, project_id: uuid.UUID) -> list[DocField]:
        await self.get(project_id, "extraction")
        return list(
            await self.session.scalars(
                select(DocField)
                .where(DocField.project_id == project_id)
                .order_by(DocField.position, DocField.created_at)
            )
        )

    async def add_field(self, project_id: uuid.UUID, data: FieldIn) -> DocField:
        existing = await self.list_fields(project_id)
        if len(existing) >= MAX_FIELDS:
            raise ValidationFailed(f"A project can have at most {MAX_FIELDS} fields")
        used = Counter(f.color for f in existing)
        field = DocField(
            project_id=project_id,
            **data.model_dump(),
            color=min(_COLORS, key=lambda c: used[c]),
            position=max((f.position for f in existing), default=-1) + 1,
        )
        self.session.add(field)
        await self._flush("This field already exists")
        await self.session.commit()
        return field

    async def update_field(self, project_id: uuid.UUID, field_id: uuid.UUID, data: FieldPatch) -> DocField:
        field = await self._field(project_id, field_id)
        for key, value in data.model_dump(exclude_none=True).items():
            setattr(field, key, value)
        await self._flush("This field already exists")
        await self.session.commit()
        return field

    async def delete_field(self, project_id: uuid.UUID, field_id: uuid.UUID) -> None:
        await self.session.delete(await self._field(project_id, field_id))
        await self.session.commit()

    async def _field(self, project_id: uuid.UUID, field_id: uuid.UUID) -> DocField:
        field = await self.session.get(DocField, field_id)
        if field is None or field.project_id != project_id:
            raise NotFound("Field")
        return field

    # ---------- files ----------

    async def list_files(self, project_id: uuid.UUID) -> list[FileOut]:
        await self.get(project_id)
        labels = select(DocLabel.file_id, func.count().label("n")).group_by(DocLabel.file_id).subquery()
        rows = await self.session.execute(
            select(DocFile, func.coalesce(labels.c.n, 0))
            .outerjoin(labels, labels.c.file_id == DocFile.id)
            .where(DocFile.project_id == project_id, DocFile.purpose == "sample")
            .order_by(DocFile.created_at, DocFile.filename)
        )
        return [FileOut.model_validate(f).model_copy(update={"label_count": n}) for f, n in rows]

    async def get_file(self, project_id: uuid.UUID, file_id: uuid.UUID) -> DocFile:
        file = await self.session.get(DocFile, file_id)
        if file is None or file.project_id != project_id:
            raise NotFound("File")
        return file

    async def upload(
        self, project_id: uuid.UUID, uploads: list[UploadedFile], type_id: uuid.UUID | None, actor: Actor
    ) -> list[FileOut]:
        project = await self.get(project_id)
        if type_id:
            await self._type(project_id, type_id)
        known = set(
            await self.session.scalars(
                select(DocFile.sha256).where(DocFile.project_id == project_id, DocFile.purpose == "sample")
            )
        )
        if len(known) + len(uploads) > MAX_FILES:
            raise ValidationFailed(f"A project can have at most {MAX_FILES} files")
        created: list[DocFile] = []
        try:
            for upload in uploads:
                file = await store_file(self.session, project.id, upload, "sample")
                created.append(file)
                if file.sha256 in known:
                    raise Conflict(f"{file.filename} is already in this project")
                known.add(file.sha256)
                file.doc_type_id = type_id
            self.audit.record(
                actor,
                "documents.files_uploaded",
                target_type="document_project",
                target_id=project.id,
                count=len(created),
            )
            await self.session.commit()
        except BaseException:
            await self.session.rollback()
            for file in created:
                await get_storage().delete_prefix(file.storage_prefix)
            raise
        return [FileOut.model_validate(f) for f in created]

    async def update_files(self, project_id: uuid.UUID, data: FilesPatch) -> None:
        files = list(
            await self.session.scalars(
                select(DocFile).where(
                    DocFile.project_id == project_id, DocFile.purpose == "sample", DocFile.id.in_(data.file_ids)
                )
            )
        )
        if len(files) != len(set(data.file_ids)):
            raise NotFound("File")
        if data.doc_type_id:
            await self._type(project_id, data.doc_type_id)
        for file in files:
            if "doc_type_id" in data.model_fields_set:
                file.doc_type_id = data.doc_type_id
            if data.held_out is not None:
                file.held_out = data.held_out
        await self.session.commit()

    async def delete_file(self, project_id: uuid.UUID, file_id: uuid.UUID, actor: Actor) -> None:
        file = await self.get_file(project_id, file_id)
        if file.purpose != "sample":
            raise NotFound("File")
        await self.session.delete(file)
        self.audit.record(
            actor, "documents.file_deleted", target_type="document_project", target_id=project_id, file=str(file_id)
        )
        await self.session.commit()
        await get_storage().delete_prefix(file.storage_prefix)

    async def image(self, project_id: uuid.UUID, file_id: uuid.UUID, page: int, side: int | None) -> PageImage:
        file = await self.get_file(project_id, file_id)
        if not 1 <= page <= len(file.pages):
            raise NotFound("Page")
        try:
            image = await page_image(file, page)
            return await asyncio.to_thread(thumbnail, image, side) if side else image
        except (PageError, FileNotFoundError) as exc:
            raise ValidationFailed("This page could not be displayed") from exc

    # ---------- text of a page (needs a reading model) ----------

    async def reading_model(self, project: DocProject) -> AIModel:
        model = await self.session.get(AIModel, project.reading_model_id) if project.reading_model_id else None
        if model is None:
            raise ReadingModelMissing()
        return model

    async def queue_read(self, project_id: uuid.UUID, file_id: uuid.UUID) -> None:
        model = await self.reading_model(await self.get(project_id))
        file = await self.get_file(project_id, file_id)
        enqueue(self.session, READ_JOB, {"file_id": str(file.id), "reading_model_id": str(model.id)})
        await self.session.commit()

    async def words(self, project_id: uuid.UUID, file_id: uuid.UUID, page: int) -> dict | None:
        """Words already read on this page with positions in 0..1, or None when it has not been read."""
        project = await self.get(project_id)
        file = await self.get_file(project_id, file_id)
        model = await self.session.get(AIModel, project.reading_model_id) if project.reading_model_id else None
        read = await cached_read(self.session, file, page, model) if model else None
        if read is None:
            return None
        size = (read["width"], read["height"])
        return {
            "words": [
                {"content": w["content"], "polygon": [v / size[i % 2] for i, v in enumerate(w["polygon"])]}
                for w in read["words"]
            ]
        }

    # ---------- labels (extraction) ----------

    async def labels(self, project_id: uuid.UUID, file_id: uuid.UUID) -> list[DocLabel]:
        await self.get_file(project_id, file_id)
        return list(
            await self.session.scalars(
                select(DocLabel).where(DocLabel.file_id == file_id).order_by(DocLabel.created_at, DocLabel.row)
            )
        )

    async def save_labels(self, project_id: uuid.UUID, file_id: uuid.UUID, labels: list[Label]) -> list[DocLabel]:
        file = await self.get_file(project_id, file_id)
        fields = {f.id: f for f in await self.list_fields(project_id)}
        seen = set()
        for label in labels:
            field = fields.get(label.field_id)
            if field is None:
                raise ValidationFailed("A label uses a field that is not in this project")
            key = (label.field_id, label.row, label.column)
            if key in seen:
                raise ValidationFailed(f"{field.name} is labelled twice")
            seen.add(key)
            if field.kind == "table":
                if label.row is None or label.column not in {c["name"] for c in field.columns}:
                    raise ValidationFailed(f"Labels of the table {field.name} need a row and one of its columns")
            elif label.row is not None or label.column is not None:
                raise ValidationFailed(f"{field.name} is not a table")
            if (states := ON_STATES.get(field.kind)) and label.value not in states:
                raise ValidationFailed(f"{field.name} must be one of: {', '.join(states)}")
            if any(r.page > len(file.pages) for r in label.regions):
                raise ValidationFailed(f"{field.name} is labelled on a page that does not exist")
        await self.session.execute(delete(DocLabel).where(DocLabel.file_id == file.id))
        self.session.add_all(DocLabel(file_id=file.id, **label.model_dump()) for label in labels)
        await self.session.commit()
        return await self.labels(project_id, file_id)

    # ---------- helpers ----------

    async def _flush(self, conflict: str) -> None:
        try:
            await self.session.flush()
        except IntegrityError as exc:
            await self.session.rollback()
            raise Conflict(conflict) from exc

    async def _outs(self, projects: list[DocProject]) -> list[ProjectOut]:
        ids = [p.id for p in projects]

        async def counts(model, *where) -> dict:
            rows = await self.session.execute(
                select(model.project_id, func.count())
                .where(model.project_id.in_(ids), *where)
                .group_by(model.project_id)
            )
            return dict(rows.tuples().all())

        files = await counts(DocFile, DocFile.purpose == "sample")
        reviews = await counts(DocRun, DocRun.status == "needs_review")
        active = {
            project_id: f"{name} v{version}"
            for project_id, name, version in await self.session.execute(
                select(DocModel.project_id, DocModel.name, DocModel.version).where(
                    DocModel.project_id.in_(ids), DocModel.is_active
                )
            )
        }
        readers = dict(
            (
                await self.session.execute(
                    select(AIModel.id, AIModel.label).where(AIModel.id.in_([p.reading_model_id for p in projects]))
                )
            )
            .tuples()
            .all()
        )
        return [
            ProjectOut(
                id=p.id,
                created_at=p.created_at,
                kind=p.kind,
                name=p.name,
                slug=p.slug,
                description=p.description,
                reading_model_id=p.reading_model_id,
                reading_model_label=readers.get(p.reading_model_id),
                min_confidence=p.min_confidence,
                file_count=files.get(p.id, 0),
                active_model=active.get(p.id),
                review_count=reviews.get(p.id, 0),
            )
            for p in projects
        ]
