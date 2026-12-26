"""Analysis of one file: classify, compare with the expected type, then extract.

wrong type       -> rejected      (nothing is extracted)
uncertain type   -> needs_review  (a person decides, then the run continues)
right type       -> the linked extraction project's active model
"""

from __future__ import annotations

import re
import time
import uuid
from datetime import timedelta

from sqlalchemy import delete, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from workbook.core.config import get_settings
from workbook.core.db import session_factory, utcnow
from workbook.core.errors import Conflict, NotFound, ReadingModelMissing, ValidationFailed
from workbook.infrastructure.pages import ink_ratio
from workbook.infrastructure.queue import enqueue
from workbook.infrastructure.storage import get_storage
from workbook.modules.audit.service import Actor, AuditService
from workbook.modules.documents import classifier, template
from workbook.modules.documents.models import DocFile, DocModel, DocProject, DocRun, DocType
from workbook.modules.documents.reading import cached_read, page_image, read_page
from workbook.modules.documents.schemas import RunDetailOut, RunOptions, RunOut
from workbook.modules.documents.service import DocumentService, UploadedFile, store_file
from workbook.modules.documents.training import JOB_BUDGET_SECONDS, page_text
from workbook.modules.providers.models import AIModel

ANALYZE_JOB = "documents.analyze"
API_VERSION = "2026-12-26"
OPEN = ("queued", "running")


def parse_pages(spec: str | None, count: int) -> list[int]:
    """ "1-3,5" -> [1, 2, 3, 5]"""
    if spec is None:
        return list(range(1, count + 1))
    pages: set[int] = set()
    for part in spec.replace(" ", "").split(","):
        match = re.fullmatch(r"(\d{1,6})(?:-(\d{1,6}))?", part)
        if not match:
            raise ValidationFailed("Write pages like 1-3,5")
        first, last = int(match[1]), int(match[2] or match[1])
        if not 1 <= first <= last <= count:
            raise ValidationFailed(f"This file has pages 1 to {count}")
        pages.update(range(first, last + 1))
    return sorted(pages)


class AnalysisService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.documents = DocumentService(session)

    # ---------- start ----------

    async def pick_model(self, project_id: uuid.UUID, name: str | None = None, version: int | None = None) -> DocModel:
        """The version in use, unless a model ID (and version) asks for another one of this project."""
        query = select(DocModel).where(DocModel.project_id == project_id, DocModel.status == "ready")
        if name:
            query = query.where(DocModel.name == name)
        if version:
            query = query.where(DocModel.version == version)
        model = await self.session.scalar(query.order_by(DocModel.is_active.desc(), DocModel.version.desc()).limit(1))
        if model is None:
            raise NotFound("Trained model")
        return model

    async def start(
        self, kind: str, model: DocModel, upload: UploadedFile, options: RunOptions, *, source: str
    ) -> DocRun:
        if not model.reading_model_id:
            raise ReadingModelMissing()
        if model.status != "ready":
            raise ValidationFailed("This model has not finished training")
        if kind == "extract":
            if options.expected_type or options.split != "none":
                raise ValidationFailed("expected_type and split only apply to classification")
        elif options.expected_type:
            if options.split != "none":
                raise ValidationFailed("expected_type cannot be combined with split")
            trained = await self._trained_types(model)
            if options.expected_type not in trained:
                raise ValidationFailed(f"expected_type must be one of: {', '.join(sorted(trained))}")
        if kind == "workflow" and options.split != "none":
            raise ValidationFailed("A workflow handles one document per file. Use split only to classify.")
        file = await store_file(self.session, model.project_id, upload, "run")
        try:
            run = DocRun(
                project_id=model.project_id,
                file_id=file.id,
                kind=kind,
                source=source,
                model_id=model.id,
                page_numbers=parse_pages(options.pages, len(file.pages)),
                split=options.split,
                expected_type=options.expected_type,
            )
            self.session.add(run)
            await self.session.flush()
            self._enqueue(run)
            await self.session.commit()
        except BaseException:
            await self.session.rollback()
            await get_storage().delete_prefix(file.storage_prefix)
            raise
        return run

    async def _trained_types(self, model: DocModel) -> set[str]:
        """Current names of the types this model was trained on."""
        ids = [uuid.UUID(t) for t in (model.artifact or {}).get("types", [])]
        return set(await self.session.scalars(select(DocType.name).where(DocType.id.in_(ids))))

    def _enqueue(self, run: DocRun) -> None:
        enqueue(self.session, ANALYZE_JOB, {"run_id": str(run.id)}, max_attempts=get_settings().job_max_attempts)

    # ---------- read ----------

    async def list(self, project_id: uuid.UUID, status: str | None = None, limit: int = 50) -> list[RunOut]:
        await self.documents.get(project_id)
        query = (
            select(DocRun, DocFile, DocModel)
            .join(DocFile, DocFile.id == DocRun.file_id)
            .join(DocModel, DocModel.id == DocRun.model_id)
            .where(DocRun.project_id == project_id)
            .order_by(DocRun.created_at.desc())
            .limit(limit)
        )
        if status:
            query = query.where(DocRun.status == status)
        return [RunOut(**_run_fields(*row)) for row in await self.session.execute(query)]

    async def get(self, run_id: uuid.UUID, project_id: uuid.UUID) -> DocRun:
        run = await self.session.get(DocRun, run_id)
        if run is None or run.project_id != project_id:
            raise NotFound("Result")
        return run

    async def detail(self, run_id: uuid.UUID, project_id: uuid.UUID) -> RunDetailOut:
        run = await self.get(run_id, project_id)
        file, model = await self.session.get(DocFile, run.file_id), await self.session.get(DocModel, run.model_id)
        assert file and model  # both cascade to the run
        return RunDetailOut(**_run_fields(run, file, model), response=response_body(run))

    # ---------- review ----------

    async def review(self, run_id: uuid.UUID, project_id: uuid.UUID, doc_type: str | None, actor: Actor) -> DocRun:
        run = await self.session.get(DocRun, run_id, with_for_update=True)
        if run is None or run.project_id != project_id:
            raise NotFound("Result")
        if run.status != "needs_review" or run.split != "none":
            raise Conflict("This result is not waiting for a review")
        if doc_type is not None and doc_type not in {t.name for t in await self.documents.list_types(project_id)}:
            raise ValidationFailed("Choose one of the project's document types")
        run.reviewed_by, run.reviewed_type = actor.user_id, doc_type
        if doc_type is None:
            run.status, run.reason = "rejected", "rejected_by_reviewer"
        else:
            run.detected_type, run.status, run.reason = doc_type, "queued", None
            self._enqueue(run)
        AuditService(self.session).record(
            actor,
            "documents.result_reviewed",
            target_type="document_project",
            target_id=project_id,
            result=str(run.id),
            decision=doc_type or "rejected",
        )
        await self.session.commit()
        return run

    async def delete(self, run_id: uuid.UUID, project_id: uuid.UUID) -> None:
        run = await self.get(run_id, project_id)
        file = await self.documents.get_file(project_id, run.file_id)
        await self.session.delete(file)
        await self.session.commit()
        await get_storage().delete_prefix(file.storage_prefix)


def _run_fields(run: DocRun, file: DocFile, model: DocModel) -> dict:
    keys = ("id", "created_at", "project_id", "file_id", "kind", "source", "status", "reason", "error")
    keys += ("expected_type", "detected_type", "confidence", "split")
    return {
        **{k: getattr(run, k) for k in keys},
        "filename": file.filename,
        "pages": file.pages,
        "model": f"{model.name} v{model.version}",
    }


def response_body(run: DocRun) -> dict:
    """The public API's answer for a run, also shown in the studio's Result tab."""
    result = run.result or {}
    documents = result.get("documents", [])
    extracted = run.status == "succeeded" and run.kind != "classify" and len(documents) == 1
    body = {
        "operation_id": str(run.id),
        "status": run.status,
        "reason": run.reason,
        "expected_type": run.expected_type,
        "detected_type": run.detected_type,
        "confidence": run.confidence,
        "reviewed": run.reviewed_by is not None,
        "fields": documents[0].get("fields") if extracted else None,
        "createdDateTime": run.created_at.isoformat(),
        "lastUpdatedDateTime": run.updated_at.isoformat(),
        "error": run.error,
    }
    if result:
        body["analyzeResult"] = result
    return body


# ---------- job ----------


async def analyze_job(payload: dict) -> None:
    started = time.monotonic()
    async with session_factory()() as session:
        run = await session.get(DocRun, uuid.UUID(payload["run_id"]))
        if run is None or run.status not in OPEN:
            return
        run.status = "running"
        await session.commit()
        file = await session.get(DocFile, run.file_id)
        model = await session.get(DocModel, run.model_id)
        assert file and model
        job = _Analysis(session, run, file, started)
        if not await job.process(model):
            enqueue(session, ANALYZE_JOB, payload, max_attempts=get_settings().job_max_attempts)
        await session.commit()


class _Analysis:
    def __init__(self, session: AsyncSession, run: DocRun, file: DocFile, started: float) -> None:
        self.session, self.run, self.file, self.started = session, run, file, started

    def _finish(self, status: str, reason: str | None = None) -> bool:
        self.run.status, self.run.reason = status, reason
        return True

    async def _reads(self, model: DocModel) -> dict[int, dict] | None:
        """Every selected page, or None when this job ran out of time and must be continued by another."""
        reader = await self.session.get(AIModel, model.reading_model_id) if model.reading_model_id else None
        if reader is None:
            raise ReadingModelMissing()
        reads = {}
        for page in self.run.page_numbers:
            cached = await cached_read(self.session, self.file, page, reader)
            if cached is None and time.monotonic() - self.started > JOB_BUDGET_SECONDS:
                return None
            reads[page] = cached or await read_page(self.session, self.file, page, reader)
        return reads

    async def process(self, model: DocModel) -> bool:
        """Returns False when another job has to continue."""
        if self.run.kind == "extract":
            return await self._extract(model)
        if self.run.reviewed_type is None:
            reads = await self._reads(model)
            if reads is None:
                return False
            if (reason := await self._classify(model, reads)) is not None:
                return self._finish("needs_review", reason)
        if self.run.expected_type and self.run.detected_type != self.run.expected_type:
            return self._finish("rejected", "document_type_mismatch")
        if self.run.kind == "classify":
            return self._finish("succeeded")
        return await self._route()

    async def _classify(self, model: DocModel, reads: dict[int, dict]) -> str | None:
        """Fills in the detected type(s). Returns why a person must look at it, if so."""
        artifact = model.artifact or {}
        project = await self.session.get(DocProject, self.run.project_id)
        assert project
        types = {
            str(t.id): t for t in await self.session.scalars(select(DocType).where(DocType.project_id == project.id))
        }

        def judge(numbers: list[int]) -> tuple[classifier.Prediction | None, str | None]:
            text = "\n".join(page_text(reads[n]) for n in numbers)
            prediction = classifier.predict(artifact, text)
            if prediction is None:  # nothing in common with any sample: a blank page or a stranger
                return None, "unrecognised_document" if text.strip() else "no_text"
            if prediction.type not in types:
                return prediction, "type_was_deleted"
            if not prediction.known:
                return prediction, "unrecognised_document"
            limit = types[prediction.type].min_confidence
            if prediction.confidence < (project.min_confidence if limit is None else limit):
                return prediction, "low_confidence"
            return prediction, None

        pages = self.run.page_numbers
        groups = [[n] for n in pages] if self.run.split != "none" else [pages]
        judged = [(g, *judge(g)) for g in groups]
        if self.run.split == "auto":  # neighbouring pages of the same type are one document
            merged: list = []
            for group, prediction, reason in judged:
                previous = merged[-1] if merged else None
                if previous and prediction and previous[1] and previous[1].type == prediction.type:
                    previous[0].extend(group)
                else:
                    merged.append((group, prediction, reason))
            judged = [(g, *judge(g)) for g, *_ in merged]

        def name(type_id: str) -> str:
            return types[type_id].name if type_id in types else model.dataset["types"].get(type_id, "unknown")

        documents = []
        for group, prediction, reason in judged:
            documents.append(
                {
                    "docType": name(prediction.type) if prediction else None,
                    "confidence": prediction.confidence if prediction else None,
                    "reason": reason,
                    "boundingRegions": [self._whole_page(n) for n in group],
                    "scores": {name(t): p for t, p in prediction.scores.items()} if prediction else {},
                }
            )
        self.run.result = self._result(model, reads, documents)
        if self.run.split == "none":
            self.run.detected_type, self.run.confidence = documents[0]["docType"], documents[0]["confidence"]
        return next((d["reason"] for d in documents if d["reason"]), None)

    async def _route(self) -> bool:
        """Send an accepted document to the extraction project linked to its type."""
        if self.run.extraction_model_id is None:
            target = await self.session.scalar(
                select(DocType.extraction_project_id).where(
                    DocType.project_id == self.run.project_id, DocType.name == self.run.detected_type
                )
            )
            if target is None:
                return self._finish("succeeded", "no_extraction_linked")
            self.run.extraction_model_id = await self.session.scalar(
                select(DocModel.id).where(DocModel.project_id == target, DocModel.is_active)
            )
            if self.run.extraction_model_id is None:
                return self._finish("failed", "extraction_model_not_trained")
        model = await self.session.get(DocModel, self.run.extraction_model_id)
        assert model
        return await self._extract(model)

    async def _extract(self, model: DocModel) -> bool:
        reads = await self._reads(model)
        if reads is None:
            return False
        project = await self.session.get(DocProject, model.project_id)
        assert project and model.artifact
        # Page 1 of the form is the first selected page, whatever its number in the file.
        number = dict(enumerate(self.run.page_numbers, 1))
        marks = {f["page"] for f in model.artifact["fields"] if f["kind"] in template.ON_STATES and "page" in f}
        images = {n: (await page_image(self.file, number[n])).data for n in marks if n in number}
        found = template.extract(
            model.artifact,
            {n: reads[page] for n, page in number.items()},
            lambda page, box: ink_ratio(images[page], box),
        )
        layout = _Layout(self.file, reads)
        warnings = [{**w, "page": number.get(w["page"], w["page"])} if "page" in w else w for w in found.warnings]
        fields = {}
        for name, value in found.fields.items():
            fields[name] = _public_field(value, number, layout)
            for path, confidence in _confidences(name, fields[name]):
                if confidence < project.min_confidence:
                    warnings.append({"code": "low_confidence", "field": path})
        document = {
            "docType": self.run.detected_type or model.name,
            "confidence": self.run.confidence,
            "boundingRegions": [
                {"pageNumber": number[n], "polygon": layout.scale(number[n], boxes)}
                for n, boxes in found.regions.items()
            ],
            "fields": fields,
        }
        self.run.result = {**self._result(model, reads, [document], layout), "warnings": warnings}
        if all(len(f) == 1 for f in fields.values()):
            return self._finish("failed", "form_not_recognised" if not found.regions else "no_fields_found")
        return self._finish("succeeded")

    def _whole_page(self, page: int) -> dict:
        size = self.file.pages[page - 1]
        w, h = size["width"], size["height"]
        return {"pageNumber": page, "polygon": [0, 0, w, 0, w, h, 0, h]}

    def _result(
        self, model: DocModel, reads: dict[int, dict], documents: list[dict], layout: _Layout | None = None
    ) -> dict:
        layout = layout or _Layout(self.file, reads)
        return {
            "apiVersion": API_VERSION,
            "modelId": model.name,
            "modelVersion": model.version,
            "stringIndexType": "unicodeCodePoint",
            "contentFormat": "text",
            "content": layout.content,
            "pages": layout.pages,
            "documents": documents,
        }


class _Layout:
    """The text of all pages with positions in the file's own unit and offsets into `content`."""

    def __init__(self, file: DocFile, reads: dict[int, dict]) -> None:
        self.sizes = {n: file.pages[n - 1] for n in reads}
        self.spans: dict[int, list[dict]] = {}
        self.pages: list[dict] = []
        parts: list[str] = []
        length = 0

        def add(text: str) -> int:
            nonlocal length
            start = length
            parts.append(text)
            length += len(text)
            return start

        for n, read in reads.items():
            size = self.sizes[n]
            fx, fy = size["width"] / read["width"], size["height"] / read["height"]

            def scaled(polygon: list[float], fx: float = fx, fy: float = fy) -> list[float]:
                return [round(v * (fy if i % 2 else fx), 4) for i, v in enumerate(polygon)]

            if parts:
                add("\n")
            page_start, spans, words = length, [], []
            line_of = [_line_of(w, read["lines"]) for w in read["words"]]
            for i, word in enumerate(read["words"]):
                if i:
                    add(" " if line_of[i] == line_of[i - 1] else "\n")
                spans.append({"offset": add(word["content"]), "length": len(word["content"])})
                words.append(
                    {
                        "content": word["content"],
                        "polygon": scaled(word["polygon"]),
                        "confidence": word["confidence"],
                        "span": spans[-1],
                    }
                )
            self.spans[n] = spans
            self.pages.append(
                {
                    "pageNumber": n,
                    "angle": read["angle"],
                    "width": size["width"],
                    "height": size["height"],
                    "unit": size["unit"],
                    "words": words,
                    "lines": [
                        {
                            "content": line["content"],
                            "polygon": scaled(line["polygon"]),
                            "spans": merge_spans([s for s, own in zip(spans, line_of, strict=True) if own == k]),
                        }
                        for k, line in enumerate(read["lines"])
                    ],
                    "spans": [{"offset": page_start, "length": length - page_start}],
                }
            )
        self.content = "".join(parts)

    def scale(self, page: int, boxes: list[template.Box]) -> list[float]:
        size = self.sizes[page]
        left, top = min(b[0] for b in boxes) * size["width"], min(b[1] for b in boxes) * size["height"]
        right, bottom = max(b[2] for b in boxes) * size["width"], max(b[3] for b in boxes) * size["height"]
        return [round(v, 4) for v in (left, top, right, top, right, bottom, left, bottom)]


def _line_of(word: dict, lines: list[dict]) -> int | None:
    x, y = sum(word["polygon"][::2]) / 4, sum(word["polygon"][1::2]) / 4
    for k, line in enumerate(lines):
        xs, ys = line["polygon"][::2], line["polygon"][1::2]
        if min(xs) <= x <= max(xs) and min(ys) <= y <= max(ys):
            return k
    return None


def merge_spans(spans: list[dict]) -> list[dict]:
    """Join spans that are only separated by the one space or line break between words."""
    merged: list[dict] = []
    for span in spans:
        if merged and merged[-1]["offset"] + merged[-1]["length"] + 1 == span["offset"]:
            merged[-1]["length"] += span["length"] + 1
        else:
            merged.append(dict(span))
    return merged


def _public_field(value: dict, number: dict[int, int], layout: _Layout) -> dict:
    """Replace the internal position (page, box, word indexes) with Azure-style regions and spans."""
    if "valueArray" in value:
        return {
            "type": "array",
            "valueArray": [
                {
                    "type": "object",
                    "valueObject": {k: _public_field(v, number, layout) for k, v in row["valueObject"].items()},
                }
                for row in value["valueArray"]
            ],
        }
    if "box" not in value:
        return value
    page = number[value["page"]]
    out = {k: v for k, v in value.items() if k not in ("page", "box", "words")}
    out["boundingRegions"] = [{"pageNumber": page, "polygon": layout.scale(page, [value["box"]])}]
    if "words" in value:
        out["spans"] = merge_spans([layout.spans[page][i] for i in value["words"]])
    return out


def _confidences(path: str, value: dict) -> list[tuple[str, float]]:
    if "valueArray" in value:
        return [
            found
            for i, row in enumerate(value["valueArray"])
            for column, cell in row["valueObject"].items()
            for found in _confidences(f"{path}[{i}].{column}", cell)
        ]
    return [(path, value["confidence"])] if value.get("confidence") is not None else []


async def on_analyze_failure(payload: dict, message: str) -> None:
    async with session_factory()() as session:
        await session.execute(
            update(DocRun)
            .where(DocRun.id == uuid.UUID(payload["run_id"]), DocRun.status.in_(OPEN))
            .values(status="failed", reason="analysis_failed", error=message.split(": ", 1)[-1][:1000])
        )
        await session.commit()


async def delete_expired() -> int:
    """Remove analysed files and their results after the retention period."""
    settings, now = get_settings(), utcnow()
    async with session_factory()() as session:
        files = list(
            await session.scalars(
                select(DocFile)
                .outerjoin(DocRun, DocRun.file_id == DocFile.id)
                .where(
                    DocFile.purpose == "run",
                    or_(
                        DocRun.id.is_(None),  # its result went away with a deleted model
                        (DocRun.status != "needs_review")
                        & (DocRun.updated_at < now - timedelta(hours=settings.document_result_ttl_hours)),
                        DocRun.updated_at < now - timedelta(days=settings.document_review_ttl_days),
                    ),
                )
                .limit(500)
            )
        )
        if not files:
            return 0
        await session.execute(delete(DocFile).where(DocFile.id.in_([f.id for f in files])))
        await session.commit()
    for file in files:
        await get_storage().delete_prefix(file.storage_prefix)
    return len(files)
