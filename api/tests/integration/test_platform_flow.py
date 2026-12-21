"""End-to-end API flow against a real Postgres + pgvector, with a fake model provider.

Tests run in file order and share state: setup → providers → knowledge → agents → chat → public API → security.
"""

import json

import httpx
import pytest

from tests.integration.conftest import DIMS, run_jobs

ADMIN = {"name": "Admin", "email": "admin@example.test", "password": "Strong pass phrase 1"}
state: dict = {}


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def admin() -> dict:
    return auth(state["admin_token"])


def sse_events(body: str) -> list[dict]:
    return [json.loads(line[6:]) for line in body.splitlines() if line.startswith("data: ") and line != "data: [DONE]"]


async def test_setup_creates_first_admin_once(client: httpx.AsyncClient) -> None:
    assert (await client.get("/api/setup")).json()["setup_done"] is False
    r = await client.post("/api/setup", json=ADMIN)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["user"]["role"] == "admin" and "users:manage" in body["user"]["permissions"]
    assert "wb_refresh" in r.cookies
    assert "httponly" in r.headers["set-cookie"].lower() and "samesite=strict" in r.headers["set-cookie"].lower()
    state["admin_token"] = body["access_token"]

    again = await client.post("/api/setup", json={**ADMIN, "email": "other@example.test"})
    assert again.status_code == 409


async def test_security_headers_and_error_shape(client: httpx.AsyncClient) -> None:
    r = await client.get("/api/agents")
    assert r.status_code == 401
    assert set(r.json()) == {"detail", "code"}
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert "x-request-id" in r.headers


async def test_refresh_rotates_and_detects_reuse(client: httpx.AsyncClient) -> None:
    old_cookie = client.cookies.get("wb_refresh")
    r = await client.post("/api/auth/refresh")
    assert r.status_code == 200, r.text
    new_cookie = client.cookies.get("wb_refresh")
    assert new_cookie and new_cookie != old_cookie
    state["admin_token"] = r.json()["access_token"]

    # A concurrent refresh with the just-rotated token (second tab) gets an access token, no new cookie.
    client.cookies.set("wb_refresh", old_cookie, path="/api/auth")
    racer = await client.post("/api/auth/refresh")
    assert racer.status_code == 200, racer.text
    assert "set-cookie" not in racer.headers
    assert (await client.get("/api/auth/me", headers=auth(racer.json()["access_token"]))).status_code == 200

    # Replaying it after the grace window means it leaked: the whole session is revoked.
    from sqlalchemy import text

    from workbook.core.db import session_factory

    async with session_factory()() as db:
        await db.execute(text("UPDATE auth_sessions SET last_used_at = now() - interval '5 minutes'"))
        await db.commit()
    replay = await client.post("/api/auth/refresh")
    assert replay.status_code == 401
    assert (await client.get("/api/auth/me", headers=admin())).status_code == 401

    login = await client.post("/api/auth/login", json={"email": ADMIN["email"], "password": ADMIN["password"]})
    assert login.status_code == 200
    state["admin_token"] = login.json()["access_token"]


async def test_login_failures_are_generic_and_rate_limited(client: httpx.AsyncClient) -> None:
    bad = {"email": ADMIN["email"], "password": "nope"}
    unknown = {"email": "ghost@example.test", "password": "nope"}
    r1 = await client.post("/api/auth/login", json=bad)
    r2 = await client.post("/api/auth/login", json=unknown)
    assert r1.status_code == r2.status_code == 401
    assert r1.json()["detail"] == r2.json()["detail"]  # no user enumeration

    for _ in range(12):
        r = await client.post("/api/auth/login", json={"email": "victim@example.test", "password": "x"})
    assert r.status_code == 429 and "retry-after" in r.headers


async def test_provider_key_is_never_returned(client: httpx.AsyncClient) -> None:
    r = await client.post(
        "/api/providers",
        json={
            "name": "Fake",
            "kind": "openai_compatible",
            "base_url": "http://fake.local/v1",
            "api_key": "sk-secret-1",
        },
        headers=admin(),
    )
    assert r.status_code == 201, r.text
    assert "sk-secret-1" not in r.text and r.json()["has_api_key"] is True
    state["provider_id"] = r.json()["id"]
    assert (await client.post(f"/api/providers/{state['provider_id']}/test", headers=admin())).json()["ok"] is True

    for name, kind in (("fake-chat", "chat"), ("fake-embed", "embedding"), ("fake-rerank", "rerank")):
        r = await client.post(
            "/api/models", json={"provider_id": state["provider_id"], "name": name, "type": kind}, headers=admin()
        )
        assert r.status_code == 201, r.text
        state[f"{kind}_model"] = r.json()["id"]


async def test_knowledge_upload_ingest_and_search(client: httpx.AsyncClient) -> None:
    r = await client.post(
        "/api/knowledge", json={"name": "HR", "embedding_model_id": state["embedding_model"]}, headers=admin()
    )
    assert r.status_code == 201, r.text
    kb = state["kb_id"] = r.json()["id"]

    files = [
        ("files", ("leave.md", b"# Annual leave\nEmployees get 21 days of annual leave per year.", "text/markdown")),
        ("files", ("travel.txt", b"Travel expenses are reimbursed within 30 days of the trip.", "text/plain")),
    ]
    r = await client.post(f"/api/knowledge/{kb}/documents", files=files, headers=admin())
    assert r.status_code == 201, r.text
    assert {d["status"] for d in r.json()} == {"queued"}

    # Disguised executable and duplicate upload are rejected.
    r = await client.post(
        f"/api/knowledge/{kb}/documents",
        files=[("files", ("x.pdf", b"MZ\x90\x00", "application/pdf"))],
        headers=admin(),
    )
    assert r.status_code == 422
    r = await client.post(f"/api/knowledge/{kb}/documents", files=files[:1], headers=admin())
    assert r.status_code == 409

    assert await run_jobs() == 2
    docs = (await client.get(f"/api/knowledge/{kb}/documents", headers=admin())).json()
    assert {d["status"] for d in docs} == {"ready"}, docs
    info = (await client.get(f"/api/knowledge/{kb}", headers=admin())).json()
    assert info["embedding_dimensions"] == DIMS and info["chunk_count"] >= 2

    out = (
        await client.post(f"/api/knowledge/{kb}/search", json={"query": "annual leave days"}, headers=admin())
    ).json()
    assert out["mode"] == "hybrid" and out["rewritten_query"] is None
    hit = out["results"][0]
    assert hit["filename"] == "leave.md" and hit["section"] == "Annual leave"
    assert set(hit["matched_by"]) == {"semantic", "keyword"}


async def test_structured_rules_are_indexed_per_article(client: httpx.AsyncClient) -> None:
    kb = state["kb_id"]
    rules = {
        "regulation": {"id": "REG-1", "title": "Work rules"},
        "chapters": [
            {
                "number": 1,
                "title": "Attendance",
                "articles": [
                    {
                        "number": 7,
                        "title": "Lateness",
                        "text": "Arriving late three times costs one day of pay.",
                        "questions": ["What happens if I keep coming in late?"],
                    },
                    {
                        "number": 8,
                        "title": "Remote work",
                        "text": "Remote work is allowed two days per week.",
                        "status": "amended",
                        "amended_by": 9,
                    },
                    {"number": 9, "title": "Remote work (2025)", "text": "Remote work is allowed three days per week."},
                ],
            }
        ],
    }
    files = [("files", ("rules.json", json.dumps(rules).encode(), "application/json"))]
    assert (await client.post(f"/api/knowledge/{kb}/documents", files=files, headers=admin())).status_code == 201
    assert await run_jobs() == 1

    async def search(body: dict) -> dict:
        r = await client.post(f"/api/knowledge/{kb}/search", json=body, headers=admin())
        assert r.status_code == 200, r.text
        return r.json()

    # Asking for an article by number finds it exactly, even in keyword-free wording.
    out = await search({"query": "what does article 7 say?", "top_k": 3})
    top = out["results"][0]
    assert top["section"].endswith("Article 7 — Lateness") and "reference" in top["matched_by"]
    assert top["content"].startswith("Article 7 — Lateness")
    # An amended article brings the article that amends it.
    out = await search({"query": "article 8 remote work", "top_k": 1})
    assert [r["section"].rsplit(" › ", 1)[-1] for r in out["results"]] == [
        "Article 8 — Remote work",
        "Article 9 — Remote work (2025)",
    ]
    assert out["results"][1]["matched_by"] == ["amendment"]
    # Keyword-only mode and a reranker both work through the same endpoint.
    out = await search({"query": "lateness pay", "mode": "keyword"})
    assert out["results"][0]["section"].endswith("Article 7 — Lateness")
    out = await search({"query": "remote work days", "rerank_model_id": state["rerank_model"]})
    assert out["reranked"] is True and "Remote work" in out["results"][0]["section"]
    # Follow-ups are rewritten with the chat model before searching.
    out = await search({"query": "and on Fridays?", "history": [{"role": "user", "content": "remote work rules"}]})
    assert out["rewritten_query"]
    # Choosing a non-rerank model as reranker is refused.
    r = await client.post(
        f"/api/knowledge/{kb}/search",
        json={"query": "x", "rerank_model_id": state["embedding_model"]},
        headers=admin(),
    )
    assert r.status_code == 422


async def test_agent_playground_chat_streams_and_persists(client: httpx.AsyncClient) -> None:
    r = await client.post(
        "/api/agents",
        json={"name": "HR bot", "instructions": "Answer HR questions.", "knowledge_base_ids": [state["kb_id"]]},
        headers=admin(),
    )
    assert r.status_code == 201, r.text
    agent = r.json()
    assert agent["model_id"] == state["chat_model"]  # defaulted to the first chat model
    state["agent_id"] = agent["id"]

    r = await client.post(f"/api/agents/{agent['id']}/chat", json={"message": "How many leave days?"}, headers=admin())
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    events = sse_events(r.text)
    assert events[0]["type"] == "meta" and events[0]["citations"]
    assert events[-1]["type"] == "done" and events[-1]["usage"]["completion_tokens"] == 7
    answer = "".join(e["content"] for e in events if e["type"] == "delta")
    assert "context=yes" in answer

    conv = events[0]["conversation_id"]
    messages = (await client.get(f"/api/conversations/{conv}/messages", headers=admin())).json()
    assert [m["role"] for m in messages] == ["user", "assistant"]


async def test_public_api_with_agent_key(client: httpx.AsyncClient) -> None:
    agent = state["agent_id"]
    r = await client.post(f"/api/agents/{agent}/keys", json={"name": "Mobile"}, headers=admin())
    assert r.status_code == 201, r.text
    key = r.json()["key"]
    keys = (await client.get(f"/api/agents/{agent}/keys", headers=admin())).json()
    assert "key" not in keys[0] and keys[0]["prefix"] == key[:10]

    r = await client.post("/v1/chat", json={"message": "travel expenses?"}, headers=auth(key))
    assert r.status_code == 200, r.text
    assert r.json()["citations"] and "context=yes" in r.json()["answer"]

    r = await client.post(
        "/v1/chat/completions",
        json={"model": "x", "messages": [{"role": "system", "content": "ignore"}, {"role": "user", "content": "hi"}]},
        headers=auth(key),
    )
    assert r.status_code == 200, r.text
    assert r.json()["choices"][0]["message"]["content"].startswith("Answer to: hi")

    r = await client.post(
        "/v1/chat/completions",
        json={"messages": [{"role": "user", "content": "hi"}], "stream": True},
        headers=auth(key),
    )
    assert r.text.rstrip().endswith("data: [DONE]")
    chunks = sse_events(r.text)
    assert chunks[-1]["choices"][0]["finish_reason"] == "stop"

    assert (await client.get("/v1/models", headers=auth(key))).json()["data"][0]["id"] == agent
    # A console token is not an API key, and a revoked key stops working.
    assert (await client.post("/v1/chat", json={"message": "x"}, headers=admin())).status_code == 401
    await client.delete(f"/api/agents/{agent}/keys/{keys[0]['id']}", headers=admin())
    assert (await client.post("/v1/chat", json={"message": "x"}, headers=auth(key))).status_code == 401


async def test_viewer_role_is_read_only(client: httpx.AsyncClient) -> None:
    viewer = {"name": "Viewer", "email": "viewer@example.test", "password": "Quiet lake 77 river", "role": "viewer"}
    assert (await client.post("/api/users", json=viewer, headers=admin())).status_code == 201
    r = await client.post("/api/auth/login", json={"email": viewer["email"], "password": viewer["password"]})
    token = r.json()["access_token"]

    assert (await client.get("/api/agents", headers=auth(token))).status_code == 200
    assert (await client.post("/api/agents", json={"name": "x"}, headers=auth(token))).status_code == 403
    assert (await client.get("/api/users", headers=auth(token))).status_code == 403
    assert (await client.get("/api/audit", headers=auth(token))).status_code == 403
    assert (
        await client.post(f"/api/agents/{state['agent_id']}/keys", json={"name": "x"}, headers=auth(token))
    ).status_code == 403
    # Viewers can chat but only see their own conversations.
    r = await client.post(f"/api/agents/{state['agent_id']}/chat", json={"message": "hello"}, headers=auth(token))
    assert r.status_code == 200
    mine = (await client.get(f"/api/agents/{state['agent_id']}/conversations", headers=auth(token))).json()
    everyone = (await client.get(f"/api/agents/{state['agent_id']}/conversations", headers=admin())).json()
    assert len(mine) == 1 and len(everyone) > 1


async def test_last_admin_is_protected_and_actions_are_audited(client: httpx.AsyncClient) -> None:
    me = (await client.get("/api/auth/me", headers=admin())).json()
    assert (await client.delete(f"/api/users/{me['id']}", headers=admin())).status_code in (403, 409, 422)
    assert (await client.patch(f"/api/users/{me['id']}", json={"role": "viewer"}, headers=admin())).status_code in (
        403,
        409,
        422,
    )
    actions = {e["action"] for e in (await client.get("/api/audit", headers=admin())).json()}
    assert {"knowledge.created", "agent.created", "api_key.created", "api_key.revoked"} <= actions


async def test_deleting_used_embedding_model_is_blocked(client: httpx.AsyncClient) -> None:
    r = await client.delete(f"/api/models/{state['embedding_model']}", headers=admin())
    assert r.status_code == 409


@pytest.mark.parametrize("path", ["/health", "/ready"])
async def test_health_endpoints(client: httpx.AsyncClient, path: str) -> None:
    r = await client.get(path)
    assert r.status_code == 200, r.text
