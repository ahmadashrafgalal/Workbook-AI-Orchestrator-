# Backend architecture

The API is a **modular monolith**: one deployable, split into feature modules with clear
boundaries and a strict layering inside each module. It gives most of the benefits of
microservices (independent features, clear ownership, easy to reason about) without the
operational cost. A module can later be extracted into its own service if it ever needs to be.

```
api/
├── src/workbook/
│   ├── core/              Cross-cutting plumbing. Knows nothing about features.
│   │   ├── config.py        Settings from env vars (12-factor), validated at startup
│   │   ├── db.py            Async SQLAlchemy engine/session, Base, id/timestamp mixins
│   │   ├── security.py      Argon2id, JWT, keyed token hashing, Fernet secret encryption
│   │   ├── ratelimit.py     Redis fixed-window limiter (in-memory fallback)
│   │   ├── middleware.py    Request id, security headers, access log
│   │   ├── errors.py        AppError hierarchy → {detail, code} JSON
│   │   ├── http.py          Shared FastAPI deps, SSE helpers, error handlers
│   │   └── logging.py       JSON logs with request id
│   ├── infrastructure/    Adapters to the outside world, behind small interfaces
│   │   ├── llm/             LLMClient protocol, OpenAI-compatible client, Ollama model manager
│   │   ├── ocr/             OcrEngine protocol, HTTP client for a linked OCR server
│   │   ├── pages.py         PDF/image pages: safe inspection, rendering, ink measurement
│   │   ├── storage/         BlobStorage protocol, local disk implementation
│   │   ├── extractors/      PDF/DOCX/CSV/JSON/HTML/text → text, with content sniffing
│   │   ├── chunking.py      Recursive splitter (Arabic-aware)
│   │   ├── sectioning.py    Structure-aware parent sections + child units (see RETRIEVAL.md)
│   │   ├── textnorm.py      Arabic/English normalisation for keyword search
│   │   └── queue/           Postgres job queue (SKIP LOCKED, retries, backoff, leases)
│   ├── modules/           Features. Each owns its tables and its API.
│   │   ├── identity/        users, sessions, roles & permissions, login/refresh/logout
│   │   ├── audit/           append-only audit trail
│   │   ├── providers/       model providers + models (DB-configured, hot-swappable)
│   │   ├── knowledge/       knowledge bases, documents, sections/chunks, ingestion, hybrid retrieval
│   │   ├── documents/       classification and extraction projects, training, review, /v1/documents (see DOCUMENTS.md)
│   │   ├── agents/          agent definitions
│   │   ├── apikeys/         agent-scoped API keys
│   │   ├── chat/            conversations, RAG prompting, streaming, usage, stats
│   │   └── public_api/      /v1 — simple chat + OpenAI-compatible endpoints
│   ├── worker/            Background worker process (same image, different command)
│   ├── models.py          Imports every ORM model (Alembic + app)
│   └── main.py            App factory: middleware, routers, /health, /ready
├── migrations/            Alembic (schema changes are reviewed migrations, never create_all)
└── tests/                 unit/ (no I/O) and integration/ (real Postgres, fake LLM)
```

## Layering inside a module

```
router.py   HTTP only: parse input, check permission, call the service, shape the response
   ↓
service.py  Business rules and transactions; raises AppError subclasses; writes audit events
   ↓
models.py   SQLAlchemy tables owned by this module
schemas.py  Pydantic input/output models (extra fields rejected)
```

Rules:
- Routers never touch the database directly; services never import FastAPI.
- A module may call another module's **service** (e.g. agents → knowledge), never its router.
- `core/` must not import from `modules/`. `infrastructure/` must not import from `modules/`.
- External systems are reached only through `infrastructure/` interfaces, so they can be swapped
  (e.g. S3 instead of local disk, a vLLM server instead of Ollama) without touching features.

## Adding a feature

1. `modules/<name>/` with `models.py`, `schemas.py`, `service.py`, `router.py`.
2. Import the models in `workbook/models.py`; include the router in `main.py`.
3. Add a permission in `identity/permissions.py` and map it to roles.
4. `alembic revision --autogenerate -m "<name>"`, review the file, commit it.
5. Tests: unit for pure logic, integration for the HTTP flow.

## Security model

| Concern | Approach |
|---|---|
| Passwords | Argon2id, automatic rehash, strength policy, constant-time on unknown emails |
| Console sessions | 15-min JWT access token held **in memory** by the UI + opaque refresh token in an `httpOnly; SameSite=Strict` cookie, rotated on every use; replaying an old refresh token revokes the session; sessions are server-side and revocable |
| Authorization | Roles `admin / editor / viewer` → fine-grained permissions checked on every route |
| API keys | Agent-scoped, shown once, stored as HMAC-SHA256 keyed hash, optional expiry, revocable |
| Provider secrets | Fernet-encrypted at rest with a separate `ENCRYPTION_KEY`; never returned by the API |
| Document files | Editors and admins only, page images `no-store`, no document text in logs, analysed files deleted automatically; pages go only to the configured OCR server |
| Abuse | Rate limits on login (per IP+email), console (per user), public API (per key) |
| Uploads | Size limit, extension allow-list **and** content sniffing, SHA-256 de-duplication, storage keys generated server-side (no path traversal) |
| Prompt injection | Retrieved passages are delimited and marked as data; caller system prompts on `/v1` are ignored in favour of the agent's instructions |
| Transport/HTTP | Security headers + CSP, request ids, errors never leak stack traces, docs off in production |
| Containers | Non-root user, read-only filesystem, all capabilities dropped, `no-new-privileges` |
| Accountability | Audit log for logins, user/provider/knowledge/agent/key changes |

## Scaling

- **API is stateless** — run N replicas behind a load balancer; sessions live in Postgres, rate limits in Redis.
- **Workers scale horizontally** — the queue hands each job to exactly one worker (`FOR UPDATE SKIP LOCKED`),
  with leases so a crashed worker's job is retried, and exponential backoff for provider hiccups.
- **Vector search** — one HNSW index per embedding dimension, created automatically and concurrently,
  so different embedding models coexist without a schema change.
- **Models** — providers and models are rows in the database: add OpenAI, Gemini, a vLLM cluster or a new
  Ollama model from the UI while the platform is running.
- **Migrations** run once in a dedicated `migrate` container before API/worker start.

## Operations

| Endpoint | Purpose |
|---|---|
| `GET /health` | Liveness (process up) |
| `GET /ready` | Readiness (database + Redis reachable) |

Tests: `docker compose -f docker-compose.yml -f docker-compose.test.yml run --rm api-test`
Smoke test against a running stack with real models: see `api/scripts/smoke_test.py`.
