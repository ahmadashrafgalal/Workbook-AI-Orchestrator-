"""End-to-end smoke test against a running stack with real models.

    docker run --rm --network workbook_default -v ./api/scripts:/s workbook-orchestrator-api python /s/smoke_test.py http://api:8000

Needs a fresh install (it performs first-run setup with a random admin it never prints).
Reset afterwards if you want the real first-run screen again.
"""

import json
import secrets
import sys
import time

import httpx

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
c = httpx.Client(base_url=BASE, timeout=300)


def check(label: str, ok: bool, extra: str = "") -> None:
    print(f"{'OK ' if ok else 'FAIL'} {label} {extra}".rstrip())
    if not ok:
        sys.exit(1)


def events(text: str) -> list[dict]:
    return [json.loads(x[6:]) for x in text.splitlines() if x.startswith("data: ") and x != "data: [DONE]"]


ready = c.get("/ready").json()
check("ready (db + redis)", ready["status"] == "ok", str(ready["checks"]))

email = f"smoke-{secrets.token_hex(4)}@example.test"
r = c.post("/api/setup", json={"name": "Smoke", "email": email, "password": "Pw-" + secrets.token_urlsafe(16)})
check("first-run setup", r.status_code == 200, "" if r.status_code == 200 else r.text[:200])
H = {"Authorization": "Bearer " + r.json()["access_token"]}

providers = c.get("/api/providers", headers=H).json()
local = next(p for p in providers if p["kind"] == "ollama")
check("local provider bootstrapped", local["model_count"] == 2)
check("provider reachable", c.post(f"/api/providers/{local['id']}/test", headers=H).json()["ok"])
models = c.get("/api/models", headers=H).json()
embed = next(m for m in models if m["type"] == "embedding")

kb = c.post("/api/knowledge", json={"name": "Smoke HR", "embedding_model_id": embed["id"]}, headers=H).json()
policy = (
    "# Leave policy\nEvery employee is entitled to 21 working days of paid annual leave per year.\n\n"
    "# Remote work\nEmployees may work remotely two days per week with manager approval.\n"
).encode()
r = c.post(f"/api/knowledge/{kb['id']}/documents", files=[("files", ("policy.md", policy, "text/markdown"))], headers=H)
check("upload queued", r.status_code == 201, "" if r.status_code == 201 else r.text[:200])

t0 = time.time()
while time.time() - t0 < 180:
    docs = c.get(f"/api/knowledge/{kb['id']}/documents", headers=H).json()
    if docs[0]["status"] in ("ready", "failed"):
        break
    time.sleep(1)
check("worker ingested document", docs[0]["status"] == "ready", f"{docs[0]} in {time.time() - t0:.1f}s")
info = c.get(f"/api/knowledge/{kb['id']}", headers=H).json()
check("embedding dimension recorded", bool(info["embedding_dimensions"]), str(info["embedding_dimensions"]))

hits = c.post(f"/api/knowledge/{kb['id']}/search", json={"query": "how many vacation days?"}, headers=H).json()
check("vector search (HNSW)", bool(hits) and "21" in hits[0]["content"], f"score={hits[0]['score'] if hits else None}")

agent = c.post(
    "/api/agents",
    json={"name": "Smoke agent", "instructions": "Answer briefly using the knowledge.", "knowledge_base_ids": [kb["id"]]},
    headers=H,
).json()
check("agent created with default chat model", agent["model_label"] is not None, agent["model_label"] or "")

t0 = time.time()
r = c.post(f"/api/agents/{agent['id']}/chat", json={"message": "How many annual leave days do I get?"}, headers=H)
ev = events(r.text)
answer = "".join(e.get("content", "") for e in ev if e["type"] == "delta")
check("playground streaming chat", ev[-1]["type"] == "done", f"{time.time() - t0:.1f}s: {answer[:120]!r}")
check("answer used the document", "21" in answer)

key = c.post(f"/api/agents/{agent['id']}/keys", json={"name": "smoke"}, headers=H).json()["key"]
K = {"Authorization": "Bearer " + key}
r = c.post("/v1/chat", json={"message": "Can I work from home?"}, headers=K)
check("public /v1/chat", r.status_code == 200, repr(r.json().get("answer", r.text)[:120]))
r = c.post("/v1/chat/completions", json={"model": "any", "messages": [{"role": "user", "content": "Say hi"}]}, headers=K)
check("OpenAI-compatible /v1/chat/completions", r.status_code == 200, repr(r.json()["choices"][0]["message"]["content"][:80]))
check("bad key rejected", c.post("/v1/chat", json={"message": "x"}, headers={"Authorization": "Bearer wb-nope"}).status_code == 401)

stats = c.get("/api/stats", headers=H).json()
check("stats", stats["agents"] == 1 and stats["documents"] == 1, json.dumps(stats["usage_7d"]))
print("ALL OK")
