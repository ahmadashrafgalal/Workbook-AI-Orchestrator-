"""Document intelligence end to end: label, train, classify, reject, review, extract. Reads with a fake OCR model.

Runs after test_platform_flow (file order), which needs an empty workspace. Tests share `state`.
"""

import hashlib
import io
import uuid
from datetime import timedelta
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select, update

from tests.documents_fake import FakeOcr, draw, polygon
from tests.integration.conftest import run_jobs
from workbook.core.config import get_settings
from workbook.core.db import session_factory, utcnow
from workbook.infrastructure.queue import Job
from workbook.modules.audit.service import SYSTEM
from workbook.modules.documents.models import DocFile, DocRun
from workbook.modules.identity.service import IdentityService

API = "/api/documents"
state: dict = {}
NAMES = ["علي", "سارة", "منى", "هدى", "رضا", "كامل"]


@pytest.fixture(scope="module", autouse=True)
async def users(client: httpx.AsyncClient):
    import workbook.modules.providers.service as provider_service

    original, provider_service.make_ocr_engine = provider_service.make_ocr_engine, FakeOcr
    for role in ("admin", "editor", "viewer"):
        email, password = f"docs-{role}@example.test", "Strong pass phrase 1"
        async with session_factory()() as session:
            await IdentityService(session).create_user(f"Docs {role}", email, password, role, SYSTEM)
        login = await client.post("/api/auth/login", json={"email": email, "password": password})
        state[role] = {"Authorization": f"Bearer {login.json()['access_token']}"}
    yield
    provider_service.make_ocr_engine = original


def png(name: str, data: bytes, field: str = "files") -> tuple:
    return (field, (name, data, "image/png"))


def certificate(n: int, **scan) -> bytes:
    return draw("birth_certificate", [(NAMES[n % 6], 400, 150), (f"0{n % 9 + 1}/03/1990", 400, 210)], seed=n, **scan)


def identity_card(n: int, **scan) -> bytes:
    return draw("national_id", [(NAMES[n % 6], 300, 300)], seed=100 + n, **scan)


async def ok(call, code: int = 200):
    response = await call
    assert response.status_code == code, response.text
    return response.json() if response.content else None


async def test_access_is_limited_to_editors(client: httpx.AsyncClient) -> None:
    assert (await client.get(f"{API}/projects")).status_code == 401
    assert (await client.get(f"{API}/projects", headers=state["viewer"])).status_code == 403
    assert await ok(client.get(f"{API}/projects", headers=state["editor"])) == []


async def test_projects_types_and_uploads(client: httpx.AsyncClient) -> None:
    h = state["editor"]
    body = {"kind": "classification", "name": "Engineering data", "slug": "engineering-data"}
    project = await ok(client.post(f"{API}/projects", json=body, headers=h), 201)
    assert (await client.post(f"{API}/projects", json=body, headers=h)).status_code == 409
    assert (await client.post(f"{API}/projects", json={**body, "slug": "بيانات"}, headers=h)).status_code == 422
    base = state["classifier"] = f"{API}/projects/{project['id']}"

    for name, make in (("birth_certificate", certificate), ("national_id", identity_card)):
        doc_type = await ok(client.post(f"{base}/types", json={"name": name}, headers=h), 201)
        state[name] = doc_type["id"]
        files = [png(f"{name}{n}.png", make(n)) for n in range(5)]
        uploaded = await ok(client.post(f"{base}/files", files=files, headers=h), 201)
        ids = [f["id"] for f in uploaded]
        await ok(client.patch(f"{base}/files", json={"file_ids": ids, "doc_type_id": doc_type["id"]}, headers=h))
    assert (await client.post(f"{base}/types", json={"name": "national_id"}, headers=h)).status_code == 409

    duplicate = await client.post(f"{base}/files", files=[png("again.png", certificate(0))], headers=h)
    assert duplicate.status_code == 409
    fake = await client.post(f"{base}/files", files=[png("virus.png", b"MZ\x90\x00")], headers=h)
    assert fake.status_code == 422

    listed = await ok(client.get(f"{base}/files", headers=h))
    assert len(listed) == 10 and all(f["doc_type_id"] for f in listed)
    image = await client.get(f"{base}/files/{listed[0]['id']}/pages/1/image", headers=h)
    assert image.headers["content-type"] == "image/png" and "no-store" in image.headers["cache-control"]
    small = await client.get(f"{base}/files/{listed[0]['id']}/pages/1/image?thumbnail=100", headers=h)
    assert small.headers["content-type"] == "image/jpeg" and len(small.content) < len(image.content)
    assert (await client.get(f"{base}/files/{listed[0]['id']}/pages/2/image", headers=h)).status_code == 404
    assert (
        await client.get(f"{base}/files/{listed[0]['id']}/pages/1/image", headers=state["viewer"])
    ).status_code == 403


async def test_nothing_is_faked_without_a_reading_model(client: httpx.AsyncClient) -> None:
    h, base = state["editor"], state["classifier"]
    ready = await ok(client.get(f"{base}/readiness", headers=h))
    assert ready["reading_model"] is False and ready["problems"] == []
    r = await client.post(f"{base}/models", json={"name": "engineering"}, headers=h)
    assert r.status_code == 409 and r.json()["code"] == "no_reading_model"
    file_id = (await ok(client.get(f"{base}/files", headers=h)))[0]["id"]
    r = await client.post(f"{base}/files/{file_id}/read", headers=h)
    assert r.status_code == 409 and r.json()["code"] == "no_reading_model"
    assert await ok(client.get(f"{base}/files/{file_id}/pages/1/words", headers=h)) is None
    assert await ok(client.get(f"{API}/models", headers=h)) == []


async def test_link_a_reading_model(client: httpx.AsyncClient) -> None:
    h = state["admin"]
    server = {"name": "Reader", "kind": "ocr_server", "base_url": "http://ocr.local"}
    provider = await ok(client.post("/api/providers", json=server, headers=h), 201)
    chat = {"provider_id": provider["id"], "name": "x", "type": "chat"}
    assert (await client.post("/api/models", json=chat, headers=h)).status_code == 422
    model = await ok(client.post("/api/models", json={**chat, "name": "reader", "type": "ocr"}, headers=h), 201)
    state["reader"] = model["id"]
    readers = await ok(client.get("/api/models?type=ocr", headers=state["editor"]))  # the project's choices
    assert [m["id"] for m in readers] == [model["id"]]
    linked = await ok(client.patch(state["classifier"], json={"reading_model_id": model["id"]}, headers=h))
    assert linked["reading_model_label"] == "reader"
    assert (await client.delete(f"/api/models/{model['id']}", headers=h)).status_code == 409
    assert (await client.delete(f"/api/providers/{provider['id']}", headers=h)).status_code == 409


async def test_train_the_classifier(client: httpx.AsyncClient) -> None:
    h, base = state["editor"], state["classifier"]
    held = await ok(
        client.post(
            f"{base}/files",
            files=[png("held.png", certificate(20))],
            data={"doc_type_id": state["birth_certificate"]},
            headers=h,
        ),
        201,
    )
    await ok(client.patch(f"{base}/files", json={"file_ids": [held[0]["id"]], "held_out": True}, headers=h))
    model = await ok(client.post(f"{base}/models", json={"name": "engineering"}, headers=h), 202)
    assert model["status"] == "training" and model["pages_total"] == 11
    assert (await client.post(f"{base}/models", json={"name": "engineering"}, headers=h)).status_code == 409
    calls = FakeOcr.calls
    await run_jobs()
    assert FakeOcr.calls - calls == 11
    model = (await ok(client.get(f"{API}/models?project_id={base.rsplit('/', 1)[-1]}", headers=h)))[0]
    assert model["status"] == "ready" and model["is_active"], model["error"]
    assert model["metrics"]["correct"] == 10 and model["metrics"]["held_out"] == {"samples": 1, "correct": 1}
    state["classifier_model"] = model["id"]

    # A second version reads nothing again and does not replace the one in use by itself.
    second = await ok(client.post(f"{base}/models", json={"name": "engineering"}, headers=h), 202)
    await run_jobs()
    assert FakeOcr.calls - calls == 11
    models = {m["id"]: m for m in await ok(client.get(f"{API}/models", headers=h))}
    assert second["version"] == 2 and not models[second["id"]]["is_active"]
    await ok(client.post(f"{API}/models/{second['id']}/activate", headers=h))
    assert (await client.delete(f"{API}/models/{second['id']}", headers=h)).status_code == 409
    await ok(client.post(f"{API}/models/{model['id']}/activate", headers=h))
    await ok(client.delete(f"{API}/models/{second['id']}", headers=h), 204)


async def test_label_and_train_extraction(client: httpx.AsyncClient) -> None:
    h = state["editor"]
    body = {"kind": "extraction", "name": "Birth", "slug": "birth"}
    project = await ok(client.post(f"{API}/projects", json=body, headers=h), 201)
    assert project["reading_model_id"] == state["reader"]  # the workspace's only reading model, by default
    base = state["extraction"] = f"{API}/projects/{project['id']}"
    assert (await ok(client.get(f"{base}/readiness", headers=h)))["problems"] == ["no_fields", "too_few_samples"]
    name = await ok(client.post(f"{base}/fields", json={"name": "name"}, headers=h), 201)
    born = await ok(client.post(f"{base}/fields", json={"name": "born", "value_type": "date"}, headers=h), 201)
    assert name["color"] != born["color"]
    assert (await client.post(f"{base}/fields", json={"name": "t", "kind": "table"}, headers=h)).status_code == 422
    assert (await client.post(f"{base}/types", json={"name": "x"}, headers=h)).status_code == 404

    files = [png(f"c{n}.png", certificate(n)) for n in range(6)]
    for n, file in enumerate(await ok(client.post(f"{base}/files", files=files, headers=h), 201)):
        labels = [
            {"field_id": name["id"], "value": NAMES[n], "regions": [{"page": 1, "polygon": polygon(400, 150)}]},
            {
                "field_id": born["id"],
                "value": f"0{n + 1}/03/1990",
                "regions": [{"page": 1, "polygon": polygon(400, 210)}],
            },
        ]
        url = f"{base}/files/{file['id']}/labels"
        saved = await ok(client.put(url, json={"labels": labels}, headers=h))
        assert len(saved) == 2
        for wrong in (
            [labels[0], labels[0]],
            [{**labels[0], "row": 1, "column": "a"}],
            [{**labels[0], "regions": [{"page": 2, "polygon": polygon(1, 1)}]}],
            [{**labels[0], "field_id": str(uuid.uuid4())}],
            [{**labels[0], "regions": [{"page": 1, "polygon": [2.0] * 8}]}],
        ):
            assert (await client.put(url, json={"labels": wrong}, headers=h)).status_code == 422
        assert len(await ok(client.get(url, headers=h))) == 2  # a refused save changes nothing

    await ok(client.post(f"{base}/files/{file['id']}/read", headers=h), 202)
    await run_jobs()
    words = await ok(client.get(f"{base}/files/{file['id']}/pages/1/words", headers=h))
    assert "كامل" in [w["content"] for w in words["words"]] and max(words["words"][0]["polygon"]) <= 1

    taken = await client.post(f"{base}/models", json={"name": "engineering"}, headers=h)
    assert taken.status_code == 409
    await ok(client.post(f"{base}/models", json={"name": "birth_certificate"}, headers=h), 202)
    await run_jobs()
    model = (await ok(client.get(f"{API}/models?project_id={project['id']}", headers=h)))[0]
    assert model["status"] == "ready", model["error"]
    assert model["metrics"]["fields"] == {"name": {"correct": 6, "labels": 6}, "born": {"correct": 6, "labels": 6}}

    url = f"{state['classifier']}/types/{state['birth_certificate']}"
    linked = await ok(client.patch(url, json={"extraction_project_id": project["id"]}, headers=h))
    assert linked["extraction_project_id"] == project["id"]
    assert (await client.delete(base, headers=h)).status_code == 409


async def _key(client: httpx.AsyncClient, project: str) -> dict:
    created = await ok(client.post(f"{project}/keys", json={"name": "app"}, headers=state["editor"]), 201)
    assert created["key"].startswith("wbd-")
    return {"Authorization": f"Bearer {created['key']}"}


async def _analyze(client: httpx.AsyncClient, path: str, data: bytes, key: dict, **form) -> dict:
    r = await client.post(
        f"/v1/documents/{path}:analyze", files=[png("scan.png", data, "file")], data=form, headers=key
    )
    assert r.status_code == 202, r.text
    assert r.headers["operation-location"] == f"/v1/documents/results/{r.json()['operation_id']}"
    waiting = await ok(client.get(r.headers["operation-location"], headers=key))
    assert waiting["status"] == "queued" and waiting["fields"] is None
    await run_jobs()
    return await ok(client.get(r.headers["operation-location"], headers=key))


async def test_workflow_accepts_and_extracts(client: httpx.AsyncClient) -> None:
    key = state["key"] = await _key(client, state["classifier"])
    calls = FakeOcr.calls
    scan = certificate(31, shift=(10, 6), degrees=2)
    result = await _analyze(client, "workflows/engineering-data", scan, key, expected_type="birth_certificate")
    assert FakeOcr.calls - calls == 1  # one read serves both steps
    assert result["status"] == "succeeded" and result["detected_type"] == "birth_certificate", result
    assert result["fields"]["name"]["valueString"] == NAMES[1]
    born = result["fields"]["born"]
    assert born["valueDate"] == "1990-03-05" and born["content"] == "05/03/1990" and born["confidence"] == 0.97
    content = result["analyzeResult"]["content"]
    span = born["spans"][0]
    assert content[span["offset"] : span["offset"] + span["length"]] == "05/03/1990"
    assert len(born["boundingRegions"][0]["polygon"]) == 8
    assert result["analyzeResult"]["modelId"] == "birth_certificate"


async def test_wrong_type_is_rejected_before_extraction(client: httpx.AsyncClient) -> None:
    result = await _analyze(
        client, "workflows/engineering-data", identity_card(32), state["key"], expected_type="birth_certificate"
    )
    assert result["status"] == "rejected" and result["reason"] == "document_type_mismatch"
    assert result["expected_type"] == "birth_certificate" and result["detected_type"] == "national_id"
    assert result["fields"] is None and "fields" not in result["analyzeResult"]["documents"][0]


async def test_unknown_paper_waits_for_a_person(client: httpx.AsyncClient) -> None:
    h, base = state["editor"], state["classifier"]
    first = await _analyze(client, "workflows/engineering-data", draw("invoice", [], seed=33), state["key"])
    assert first["status"] == "needs_review" and first["fields"] is None, first
    assert first["reason"] == "unrecognised_document"
    blank = await _analyze(client, "workflows/engineering-data", draw("blank page", [], seed=42), state["key"])
    assert blank["status"] == "needs_review" and blank["reason"] == "no_text"
    await ok(client.post(f"{base}/runs/{blank['operation_id']}/review", json={"doc_type": None}, headers=h))
    review = f"{base}/runs/{first['operation_id']}/review"
    assert (await client.post(review, json={"doc_type": "nonsense"}, headers=h)).status_code == 422
    rejected = await ok(client.post(review, json={"doc_type": None}, headers=h))
    assert rejected["status"] == "rejected" and rejected["reason"] == "rejected_by_reviewer"
    assert (await client.post(review, json={"doc_type": "national_id"}, headers=h)).status_code == 409

    # With a very high limit even a good certificate waits; a person confirms it and extraction continues.
    limit = f"{base}/types/{state['birth_certificate']}"
    await ok(client.patch(limit, json={"min_confidence": 1.0}, headers=h))
    second = await _analyze(client, "workflows/engineering-data", certificate(34), state["key"])
    assert second["status"] == "needs_review" and second["reason"] == "low_confidence"
    assert (await ok(client.get(base, headers=h)))["review_count"] == 1
    url = f"{base}/runs/{second['operation_id']}"
    await ok(client.post(f"{url}/review", json={"doc_type": "birth_certificate"}, headers=h))
    await run_jobs()
    done = (await ok(client.get(url, headers=h)))["response"]
    assert done["status"] == "succeeded" and done["reviewed"] and done["fields"]["name"]["content"] == NAMES[4]
    await ok(client.patch(limit, json={"min_confidence": None}, headers=h))


async def test_type_without_extraction_and_studio_tests(client: httpx.AsyncClient) -> None:
    h = state["editor"]
    result = await _analyze(client, "workflows/engineering-data", identity_card(35), state["key"])
    assert result["status"] == "succeeded" and result["reason"] == "no_extraction_linked"
    assert result["detected_type"] == "national_id" and result["fields"] is None

    url = f"{API}/models/{state['classifier_model']}/runs"
    pdf = _pdf([certificate(36), certificate(37), identity_card(38)])

    async def test_pdf(**form) -> dict:
        run = await ok(client.post(url, files=[("file", ("all.pdf", pdf))], data=form, headers=h), 202)
        await run_jobs()
        return await ok(client.get(f"{state['classifier']}/runs/{run['id']}", headers=h))

    detail = await test_pdf(split="auto")
    assert detail["status"] == "succeeded", detail["error"]
    documents = detail["response"]["analyzeResult"]["documents"]
    assert [(d["docType"], [r["pageNumber"] for r in d["boundingRegions"]]) for d in documents] == [
        ("birth_certificate", [1, 2]),
        ("national_id", [3]),
    ]
    assert detail["response"]["analyzeResult"]["pages"][0]["unit"] == "inch"
    assert len((await test_pdf(split="perPage"))["response"]["analyzeResult"]["documents"]) == 3
    assert (await test_pdf(pages="3"))["detected_type"] == "national_id"

    for form in ({"pages": "4"}, {"split": "auto", "expected_type": "national_id"}, {"expected_type": "passport"}):
        r = await client.post(url, files=[png("a.png", certificate(39), "file")], data=form, headers=h)
        assert r.status_code == 422, form
    async with session_factory()() as session:
        stored = {str(i) for i in await session.scalars(select(DocFile.id))}
    folder = Path(get_settings().storage_dir, "documents", state["classifier"].rsplit("/", 1)[-1])
    assert {p.name for p in folder.iterdir()} <= stored  # refused requests leave no files behind


async def test_reading_failure_is_reported(client: httpx.AsyncClient) -> None:
    from PIL import Image

    unreadable = io.BytesIO()
    Image.new("RGB", (30, 30)).save(unreadable, "PNG")
    file = [png("x.png", unreadable.getvalue(), "file")]
    r = await client.post("/v1/documents/workflows/engineering-data:analyze", files=file, headers=state["key"])
    for _ in range(3):  # the queue retries with a delay; skip the waiting
        async with session_factory()() as session:
            await session.execute(update(Job).where(Job.status == "queued").values(run_at=utcnow()))
            await session.commit()
        await run_jobs()
    result = await ok(client.get(r.headers["operation-location"], headers=state["key"]))
    assert result["status"] == "failed" and result["reason"] == "analysis_failed"
    assert result["error"] == "The reading model returned HTTP 500" and "analyzeResult" not in result


def _pdf(images: list[bytes]) -> bytes:
    """A PDF of these pages, which the fake reader also recognises after they were rendered again."""
    from PIL import Image

    from tests.documents_fake import PAGES, W
    from workbook.infrastructure.pages import render

    pages = [Image.open(io.BytesIO(i)).convert("RGB") for i in images]
    out = io.BytesIO()
    pages[0].save(out, "PDF", save_all=True, append_images=pages[1:])
    for number, image in enumerate(images, 1):
        rendered = render(out.getvalue(), "application/pdf", number, max_pixels=60_000_000).data
        read, size = PAGES[hashlib.sha256(image).hexdigest()], Image.open(io.BytesIO(rendered)).size
        words = [{**w, "polygon": [v * size[0] / W for v in w["polygon"]]} for w in read["words"]]
        PAGES[hashlib.sha256(rendered).hexdigest()] = {**read, "width": size[0], "height": size[1], "words": words}
    return out.getvalue()


async def test_keys_open_only_their_own_project(client: httpx.AsyncClient) -> None:
    other = await _key(client, state["extraction"])
    direct = await _analyze(client, "models/birth_certificate", certificate(40), other)
    assert direct["status"] == "succeeded" and direct["fields"]["name"]["content"] == NAMES[4]

    file = [png("a.png", certificate(41), "file")]
    for path, key in (
        ("workflows/engineering-data", other),
        ("models/engineering", other),
        ("models/birth_certificate", state["key"]),
    ):
        r = await client.post(f"/v1/documents/{path}:analyze", files=file, headers=key)
        assert r.status_code == 404, path
    foreign = await client.get(f"/v1/documents/results/{direct['operation_id']}", headers=state["key"])
    assert foreign.status_code == 404
    assert (await client.get("/v1/models", headers=other)).status_code == 401  # not an agent key
    r = await client.post("/v1/documents/workflows/engineering-data:analyze", files=file, headers=state["editor"])
    assert r.status_code == 401  # a console session is not an API key

    keys = await ok(client.get(f"{state['extraction']}/keys", headers=state["editor"]))
    await ok(client.delete(f"{state['extraction']}/keys/{keys[0]['id']}", headers=state["editor"]), 204)
    assert (await client.get(f"/v1/documents/results/{direct['operation_id']}", headers=other)).status_code == 401


async def test_expired_results_are_deleted_with_their_files(client: httpx.AsyncClient) -> None:
    from workbook.modules.documents.analysis import delete_expired

    async with session_factory()() as session:
        run = await session.scalar(select(DocRun).where(DocRun.status == "succeeded").limit(1))
        file = await session.get(DocFile, run.file_id)
        await session.execute(
            update(DocRun).where(DocRun.id == run.id).values(updated_at=utcnow() - timedelta(hours=25))
        )
        await session.commit()
    folder = Path(get_settings().storage_dir, file.storage_prefix)
    assert folder.exists()
    assert await delete_expired() == 1
    assert not folder.exists()
    async with session_factory()() as session:
        assert await session.get(DocRun, run.id) is None


async def test_deleting_projects_removes_everything(client: httpx.AsyncClient) -> None:
    h = state["editor"]
    for base in (state["classifier"], state["extraction"]):
        await ok(client.delete(base, headers=h), 204)
        assert not Path(get_settings().storage_dir, "documents", base.rsplit("/", 1)[-1]).exists()
    async with session_factory()() as session:
        assert (await session.scalars(select(DocFile))).all() == []
    actions = {e["action"] for e in await ok(client.get("/api/audit?limit=200", headers=state["admin"]))}
    assert {
        "documents.project_created",
        "documents.files_uploaded",
        "documents.training_started",
        "documents.routing_changed",
        "documents.result_reviewed",
        "documents.project_deleted",
    } <= actions


async def test_bundled_reader_is_registered_once(client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    import workbook.modules.providers.service as provider_service
    from workbook.infrastructure.llm.base import ProviderError

    settings = get_settings()
    monkeypatch.setattr(settings, "local_ocr_url", "http://ocr:8000")
    served: dict = {"models": None}

    class Server:
        def __init__(self, *_: object) -> None:
            pass

        async def list_models(self) -> list[str]:
            if served["models"] is None:
                raise ProviderError("not reachable")
            return served["models"]

    monkeypatch.setattr(provider_service, "make_client", Server)

    async def start() -> list[dict]:
        async with session_factory()() as session:
            await provider_service.ProviderService(session).bootstrap_local_ocr()
        providers = await ok(client.get("/api/providers", headers=state["admin"]))
        return [p for p in providers if p["base_url"] == "http://ocr:8000"]

    assert await start() == []  # not running yet: try again next time
    served["models"] = ["something-else"]
    assert await start() == []  # running, but not the expected model
    served["models"] = [settings.local_ocr_model]
    [local] = await start()
    assert local["name"] == "Local OCR" and local["kind"] == "ocr_server" and local["model_count"] == 1
    assert [p["id"] for p in await start()] == [local["id"]]  # never twice

    body = {"kind": "classification", "name": "Bundled", "slug": "bundled"}
    project = await ok(client.post(f"{API}/projects", json=body, headers=state["editor"]), 201)
    readers = await ok(client.get("/api/models?type=ocr", headers=state["admin"]))
    bundled = next(m for m in readers if m["provider_id"] == local["id"])
    assert project["reading_model_id"] == bundled["id"]  # preferred over the other reading model
    await ok(client.delete(f"{API}/projects/{project['id']}", headers=state["editor"]), 204)

    await ok(client.delete(f"/api/providers/{local['id']}", headers=state["admin"]), 204)
    assert await start() == []  # deleted by an admin: stays deleted
