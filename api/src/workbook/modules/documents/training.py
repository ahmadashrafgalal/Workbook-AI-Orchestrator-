"""Trained models: readiness, training jobs, versions."""

from __future__ import annotations

import asyncio
import time
import uuid

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from workbook.core.config import get_settings
from workbook.core.db import session_factory, utcnow
from workbook.core.errors import Conflict, NotFound, ReadingModelMissing, ValidationFailed
from workbook.infrastructure.pages import ink_ratio
from workbook.infrastructure.queue import enqueue
from workbook.modules.audit.service import Actor, AuditService
from workbook.modules.documents import classifier, template
from workbook.modules.documents.models import DocField, DocFile, DocLabel, DocModel, DocProject, DocType
from workbook.modules.documents.reading import page_image, read_page
from workbook.modules.documents.schemas import ModelOut, ReadinessItem, ReadinessOut, TrainIn
from workbook.modules.documents.service import READ_JOB, DocumentService
from workbook.modules.providers.models import AIModel

TRAIN_JOB = "documents.train"
MIN_SAMPLES = 5  # per document type, or labelled files of an extraction project
MIN_TYPES = 2
JOB_BUDGET_SECONDS = 240  # a job hands over to a new one after this, well inside the queue's lease


class TrainingService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.audit = AuditService(session)
        self.documents = DocumentService(session)

    # ---------- readiness ----------

    async def readiness(self, project_id: uuid.UUID) -> ReadinessOut:
        project = await self.documents.get(project_id)
        items, problems = await (
            self._classification_items(project) if project.kind == "classification" else self._extraction_items(project)
        )
        return ReadinessOut(
            reading_model=project.reading_model_id is not None, minimum=MIN_SAMPLES, items=items, problems=problems
        )

    async def _classification_items(self, project: DocProject) -> tuple[list[ReadinessItem], list[str]]:
        rows = await self.session.execute(
            select(
                DocType.name,
                func.count(DocFile.id).filter(DocFile.held_out.is_(False)),
                func.count(DocFile.id).filter(DocFile.held_out),
            )
            .outerjoin(DocFile, DocFile.doc_type_id == DocType.id)
            .where(DocType.project_id == project.id)
            .group_by(DocType.id)
            .order_by(DocType.created_at)
        )
        items = [ReadinessItem(name=n, samples=s, held_out=h) for n, s, h in rows]
        problems = []
        if len(items) < MIN_TYPES:
            problems.append("too_few_types")
        if any(i.samples < MIN_SAMPLES for i in items):
            problems.append("too_few_samples")
        return items, problems

    async def _extraction_items(self, project: DocProject) -> tuple[list[ReadinessItem], list[str]]:
        labelled = (
            select(DocFile.id, DocFile.held_out)
            .join(DocLabel, DocLabel.file_id == DocFile.id)
            .where(DocFile.project_id == project.id)
            .distinct()
            .subquery()
        )
        samples, held_out = (
            await self.session.execute(
                select(
                    func.count().filter(labelled.c.held_out.is_(False)), func.count().filter(labelled.c.held_out)
                ).select_from(labelled)
            )
        ).one()
        fields = await self.session.scalar(
            select(func.count()).select_from(DocField).where(DocField.project_id == project.id)
        )
        problems = [] if fields else ["no_fields"]
        if samples < MIN_SAMPLES:
            problems.append("too_few_samples")
        return [ReadinessItem(name=project.name, samples=samples, held_out=held_out)], problems

    # ---------- models ----------

    async def list(self, project_id: uuid.UUID | None = None) -> list[ModelOut]:
        query = (
            select(DocModel, DocProject)
            .join(DocProject, DocProject.id == DocModel.project_id)
            .order_by(DocModel.created_at.desc())
        )
        if project_id:
            await self.documents.get(project_id)
            query = query.where(DocModel.project_id == project_id)
        return [_out(m, p) for m, p in await self.session.execute(query)]

    async def get(self, model_id: uuid.UUID) -> DocModel:
        model = await self.session.get(DocModel, model_id)
        if model is None:
            raise NotFound("Trained model")
        return model

    async def start(self, project_id: uuid.UUID, data: TrainIn, actor: Actor) -> ModelOut:
        project = await self.documents.get(project_id)
        reading_model = await self.documents.reading_model(project)
        if problems := (await self.readiness(project_id)).problems:
            raise ValidationFailed(f"This project is not ready for training: {', '.join(problems)}")
        if await self.session.scalar(
            select(DocModel.id).where(DocModel.project_id == project.id, DocModel.status == "training").limit(1)
        ):
            raise Conflict("A training is already running in this project")
        owner = await self.session.scalar(select(DocModel.project_id).where(DocModel.name == data.name).limit(1))
        if owner and owner != project.id:
            raise Conflict("This model ID is used by another project")
        last = await self.session.scalar(select(func.max(DocModel.version)).where(DocModel.name == data.name))
        dataset = await (self._types_dataset(project) if project.kind == "classification" else self._labels(project))
        model = DocModel(
            project_id=project.id,
            name=data.name,
            version=(last or 0) + 1,
            description=data.description,
            reading_model_id=reading_model.id,
            dataset=dataset,
            pages_total=sum(f["pages"] for f in dataset["files"]),
        )
        self.session.add(model)
        try:
            await self.session.flush()
        except IntegrityError as exc:
            await self.session.rollback()
            raise Conflict("Another training with this model ID has just started") from exc
        self.audit.record(
            actor,
            "documents.training_started",
            target_type="document_project",
            target_id=project.id,
            model=f"{model.name} v{model.version}",
        )
        enqueue(self.session, TRAIN_JOB, {"model_id": str(model.id)}, max_attempts=get_settings().job_max_attempts)
        await self.session.commit()
        return _out(model, project)

    async def _types_dataset(self, project: DocProject) -> dict:
        types = await self.documents.list_types(project.id)
        files = await self.session.scalars(
            select(DocFile)
            .where(DocFile.project_id == project.id, DocFile.purpose == "sample", DocFile.doc_type_id.is_not(None))
            .order_by(DocFile.created_at)
        )
        return {
            "types": {str(t.id): t.name for t in types},
            "files": [
                {"id": str(f.id), "type": str(f.doc_type_id), "held_out": f.held_out, "pages": len(f.pages)}
                for f in files
            ],
        }

    async def _labels(self, project: DocProject) -> dict:
        fields = {f.id: f for f in await self.documents.list_fields(project.id)}
        rows = await self.session.execute(
            select(DocFile, DocLabel)
            .join(DocLabel, DocLabel.file_id == DocFile.id)
            .where(DocFile.project_id == project.id, DocFile.purpose == "sample")
            .order_by(DocFile.created_at)
        )
        files: dict[uuid.UUID, dict] = {}
        for file, label in rows:
            entry = files.setdefault(
                file.id, {"id": str(file.id), "held_out": file.held_out, "pages": len(file.pages), "labels": []}
            )
            entry["labels"].append(
                {
                    "field": fields[label.field_id].name,
                    "row": label.row,
                    "column": label.column,
                    "value": label.value,
                    "regions": label.regions,
                }
            )
        return {
            "fields": [
                {"name": f.name, "kind": f.kind, "value_type": f.value_type, "columns": f.columns}
                for f in fields.values()
            ],
            "files": list(files.values()),
        }

    async def activate(self, model_id: uuid.UUID, actor: Actor) -> ModelOut:
        model = await self.get(model_id)
        if model.status != "ready":
            raise ValidationFailed("Only a trained model can be used")
        await self.session.execute(
            update(DocModel).where(DocModel.project_id == model.project_id).values(is_active=False)
        )
        await self.session.execute(update(DocModel).where(DocModel.id == model.id).values(is_active=True))
        self.audit.record(
            actor,
            "documents.model_activated",
            target_type="document_project",
            target_id=model.project_id,
            model=f"{model.name} v{model.version}",
        )
        await self.session.commit()
        await self.session.refresh(model)
        return _out(model, await self.documents.get(model.project_id))

    async def delete(self, model_id: uuid.UUID, actor: Actor) -> None:
        model = await self.get(model_id)
        if model.is_active:
            raise Conflict("This model is in use. Use another version first.")
        self.audit.record(
            actor,
            "documents.model_deleted",
            target_type="document_project",
            target_id=model.project_id,
            model=f"{model.name} v{model.version}",
        )
        await self.session.delete(model)
        await self.session.commit()


def _out(model: DocModel, project: DocProject) -> ModelOut:
    return ModelOut(
        id=model.id,
        created_at=model.created_at,
        project_id=project.id,
        project_name=project.name,
        kind=project.kind,
        name=model.name,
        version=model.version,
        description=model.description,
        status=model.status,
        error=model.error,
        is_active=model.is_active,
        metrics=model.metrics,
        pages_done=model.pages_done,
        pages_total=model.pages_total,
        trained_at=model.trained_at,
    )


# ---------- job ----------


async def train_job(payload: dict) -> None:
    """Read every sample page (resuming where the last job stopped), then learn from them."""
    started = time.monotonic()
    async with session_factory()() as session:
        model = await session.get(DocModel, uuid.UUID(payload["model_id"]))
        if model is None or model.status != "training":
            return
        reader = await session.get(AIModel, model.reading_model_id) if model.reading_model_id else None
        if reader is None:
            raise ReadingModelMissing()
        reads: dict[str, dict[int, dict]] = {}
        files: dict[str, DocFile] = {}
        done = 0
        for entry in model.dataset["files"]:
            file = await session.get(DocFile, uuid.UUID(entry["id"]))
            if file is None:
                raise ValidationFailed("A sample was deleted during training. Start the training again.")
            files[entry["id"]] = file
            for page in range(1, entry["pages"] + 1):
                if time.monotonic() - started > JOB_BUDGET_SECONDS:
                    enqueue(session, TRAIN_JOB, payload, max_attempts=get_settings().job_max_attempts)
                    await session.commit()
                    return
                reads.setdefault(entry["id"], {})[page] = await read_page(session, file, page, reader)
                done += 1
                if done > model.pages_done:
                    model.pages_done = done
                    await session.commit()

        if "types" in model.dataset:
            artifact, metrics = await asyncio.to_thread(_learn_types, model.dataset, reads)
        else:
            images = {
                (entry["id"], page): (await page_image(files[entry["id"]], page)).data
                for entry in model.dataset["files"]
                for page in _mark_pages(model.dataset, entry)
            }
            artifact, metrics = await asyncio.to_thread(_learn_fields, model.dataset, reads, images)
        model.artifact, model.metrics = artifact, metrics
        model.status, model.trained_at = "ready", utcnow()
        # The first model of a project is used right away; later ones wait until a person chooses them.
        model.is_active = not await session.scalar(
            select(DocModel.id).where(DocModel.project_id == model.project_id, DocModel.is_active).limit(1)
        )
        await session.commit()


def page_text(read: dict) -> str:
    return " ".join(w["content"] for w in read["words"])


def _learn_types(dataset: dict, reads: dict) -> tuple[dict, dict]:
    names = dataset["types"]
    text = {f["id"]: "\n".join(page_text(p) for p in reads[f["id"]].values()) for f in dataset["files"]}
    empty = [f["id"] for f in dataset["files"] if not text[f["id"]].strip()]
    samples = [(text[f["id"]], f["type"]) for f in dataset["files"] if not f["held_out"] and f["id"] not in empty]
    for type_id, name in names.items():
        if sum(t == type_id for _, t in samples) < 2:
            raise ValidationFailed(f"The reading model found almost no text in the samples of “{name}”")
    artifact, metrics = classifier.train(samples)
    metrics["types"] = {
        names[t]: {**m, "predicted": {names[k]: n for k, n in m["predicted"].items()}}
        for t, m in metrics["types"].items()
    }
    metrics["files_without_text"] = empty
    held_out = [f for f in dataset["files"] if f["held_out"]]
    if held_out:
        correct = 0
        for f in held_out:
            prediction = classifier.predict(artifact, text[f["id"]])
            correct += prediction is not None and prediction.known and prediction.type == f["type"]
        metrics["held_out"] = {"samples": len(held_out), "correct": correct}
    return artifact, metrics


def _mark_pages(dataset: dict, entry: dict) -> set[int]:
    marks = {f["name"] for f in dataset["fields"] if f["kind"] in template.ON_STATES}
    return {r["page"] for label in entry["labels"] if label["field"] in marks for r in label["regions"]}


def _learn_fields(dataset: dict, reads: dict, images: dict) -> tuple[dict, dict]:
    def sample(entry: dict) -> template.Sample:
        def ink(page: int, box: template.Box) -> float:
            data = images.get((entry["id"], page))
            return ink_ratio(data, box) if data else 0.0

        return template.Sample(reads[entry["id"]], entry["labels"], ink)

    training = [sample(f) for f in dataset["files"] if not f["held_out"]]
    held_out = [sample(f) for f in dataset["files"] if f["held_out"]]
    artifact, warnings = template.train(dataset["fields"], training)
    if not artifact["pages"]:
        raise ValidationFailed(
            "The samples do not share enough printed words. This method needs papers with the same fixed form."
        )
    fold = classifier.folds([""] * len(training))
    fields = {f["name"]: [0, 0] for f in dataset["fields"]}
    for k in range(int(fold.max()) + 1):
        partial, _ = template.train(dataset["fields"], [s for s, n in zip(training, fold, strict=True) if n != k])
        held = [s for s, n in zip(training, fold, strict=True) if n == k]
        _add(fields, template.evaluate(partial, held))
    metrics = {
        "method": "cross_validation",
        "folds": int(fold.max()) + 1,
        "samples": len(training),
        "correct": sum(c for c, _ in fields.values()),
        "labels": sum(n for _, n in fields.values()),
        "fields": {name: {"correct": c, "labels": n} for name, (c, n) in fields.items()},
        "warnings": warnings,
    }
    if held_out:
        scores = template.evaluate(artifact, held_out).values()
        metrics["held_out"] = {
            "samples": len(held_out),
            "correct": sum(c for c, _ in scores),
            "labels": sum(n for _, n in scores),
        }
    return artifact, metrics


def _add(total: dict[str, list[int]], part: dict[str, list[int]]) -> None:
    for name, (correct, labels) in part.items():
        total[name][0] += correct
        total[name][1] += labels


async def on_train_failure(payload: dict, message: str) -> None:
    async with session_factory()() as session:
        await session.execute(
            update(DocModel)
            .where(DocModel.id == uuid.UUID(payload["model_id"]), DocModel.status == "training")
            .values(status="failed", error=message.split(": ", 1)[-1][:1000])
        )
        await session.commit()


async def read_file_job(payload: dict) -> None:
    """Read one sample so its words can be used while labelling."""
    started = time.monotonic()
    async with session_factory()() as session:
        file = await session.get(DocFile, uuid.UUID(payload["file_id"]))
        reader = await session.get(AIModel, uuid.UUID(payload["reading_model_id"]))
        if file is None or reader is None:
            return
        for page in range(1, len(file.pages) + 1):
            if time.monotonic() - started > JOB_BUDGET_SECONDS:
                enqueue(session, READ_JOB, payload)
                await session.commit()
                return
            await read_page(session, file, page, reader)
