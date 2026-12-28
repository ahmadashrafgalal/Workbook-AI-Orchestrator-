# Workbook AI Orchestrator

**Build, ground and ship AI agents on your own documents — with local or cloud models — from one self-hosted platform.**

Workbook AI Orchestrator connects **models**, **knowledge** and **agents** in one place, in the spirit of
Azure AI Foundry Agents, and runs entirely on your own servers with Docker Compose.

| | |
|---|---|
| 🧠 **Models** | Local models through Ollama (Qwen, Llama, …) or cloud providers (OpenAI, Google Gemini, any OpenAI-compatible server). Add, download and remove models from the UI while the platform is running. |
| 📚 **Knowledge** | Upload PDF, Word, Markdown, text, CSV, JSON and HTML. Files are extracted, chunked, embedded and indexed in PostgreSQL + pgvector (HNSW) with hybrid semantic + keyword search. |
| 🤖 **Agents** | Instructions + model + knowledge bases. Test them in a streaming playground that cites its sources. |
| 🧾 **OCR** | Recognise a paper form's type, reject the wrong ones and read its fields, with your own labelled samples. Needs an OCR model you link yourself. |
| 🔌 **API** | Every agent gets its own API keys and an **OpenAI-compatible endpoint**, so any OpenAI SDK or tool works against it. |
| 🔐 **Teams** | Users with `viewer` / `editor` / `admin` roles, audit log, rate limiting, encrypted provider keys. |
| 🌍 **Bilingual UI** | English and Arabic (RTL), light and dark themes. |

---

## Contents

- [Quick start (5 minutes)](#quick-start-5-minutes)
- [تشغيل سريع بالعربي](#تشغيل-سريع-بالعربي)
- [Architecture](#architecture)
- [Configuration](#configuration)
- [Using an agent from code](#using-an-agent-from-code)
- [Development](#development)
- [Project layout](#project-layout)
- [Everyday Docker commands](#everyday-docker-commands)
- [Troubleshooting](#troubleshooting)
- [Documentation index](#documentation-index)

---

## Quick start (5 minutes)

**You need:** Docker with Compose v2 (Docker Desktop on Windows/macOS — with WSL integration on Windows —
or Docker Engine on Linux), Git, ~6 GB free disk and ~4 GB RAM for the bundled local models.

```bash
git clone https://github.com/ahmadashrafgalal/Workbook-AI-Orchestrator-.git
cd Workbook-AI-Orchestrator-

./scripts/setup.sh --start
```

That one script:

1. creates `.env` from `.env.example` and fills every secret with a fresh random value (it never touches an existing `.env`);
2. checks that Docker is running;
3. builds the images and starts the whole stack.

Then open **<http://localhost:8080>** — the first visit asks you to create the **admin account**.

> The first start also downloads two small local models (`qwen2.5:1.5b` for chat, `qwen3-embedding:0.6b`
> for embeddings, ~1.5 GB) in the background. Follow the progress with `docker compose logs -f ollama-init`.
> Prefer cloud models only? Run `./scripts/setup.sh --cloud --start` and add OpenAI / Gemini from **Models**.

<details>
<summary>Prefer to do it by hand?</summary>

```bash
cp .env.example .env
# fill SECRET_KEY, ENCRYPTION_KEY, POSTGRES_PASSWORD, REDIS_PASSWORD — each with:  openssl rand -hex 32
docker compose up -d --build
```
</details>

### Your first agent

1. **Models** → the local Ollama provider is already registered with a chat and an embedding model.
2. **Knowledge** → create a knowledge base, upload a few documents, wait until they show *Ready*.
3. **Agents** → create an agent, pick the chat model, write its instructions, tick the knowledge base.
4. **Playground** tab → ask a question; the answer streams in with numbered source citations.
5. **API** tab → create a key and call the agent from your own app (see [below](#using-an-agent-from-code)).

A full illustrated walkthrough (Arabic) is in **[docs/tutorial/Workbook-Tutorial-AR.pdf](docs/tutorial/Workbook-Tutorial-AR.pdf)**.

---

## تشغيل سريع بالعربي

**المطلوب:** Docker (Docker Desktop مع تفعيل WSL Integration على ويندوز، أو Docker Engine على لينكس) و Git.

من داخل WSL (Ubuntu) أو أي لينكس:

```bash
git clone https://github.com/ahmadashrafgalal/Workbook-AI-Orchestrator-.git
cd Workbook-AI-Orchestrator-
./scripts/setup.sh --start
```

السكربت بيعمل ملف `.env` بأسرار عشوائية جديدة، ويتأكد إن Docker شغال، ويبني ويشغّل كل الخدمات.
بعدها افتح **<http://localhost:8080>** واعمل حساب الأدمن.

- أول تشغيل بينزّل موديلين صغيرين (~1.5 جيجا) في الخلفية — تابع بـ `docker compose logs -f ollama-init`.
- عايز موديلات سحابية بس (OpenAI / Gemini)؟ استخدم `./scripts/setup.sh --cloud --start`.
- شرح تفصيلي للتسطيب على WSL وحل المشاكل الشائعة: **[docs/GETTING_STARTED.md](docs/GETTING_STARTED.md)**.
- إزاي تشتغل على الكود مع الفريق (branches و PRs): **[CONTRIBUTING.md](CONTRIBUTING.md)**.

---

## Architecture

```
            ┌──────────── web (nginx + React SPA) :8080 ────────────┐
 browser ──▶│  /             → static UI                             │
 apps    ──▶│  /api/*, /v1/* → api                                   │
            └──────────────────────────┬────────────────────────────┘
                                       ▼
        migrate (one-shot) ──▶ api (FastAPI, stateless, N replicas)     worker (N replicas)
                                 │         │                              │
                                 ▼         ▼                              ▼
                              redis    db (PostgreSQL 16 + pgvector) ◀────┘     ollama (optional)
```

| Service | Role |
|---|---|
| `web` | nginx serving the UI and proxying `/api` + `/v1` to the API — the only published port |
| `api` | REST API, auth, chat orchestration, RAG |
| `worker` | Same image; extracts, chunks and embeds uploaded files from a Postgres job queue |
| `migrate` | Applies Alembic migrations, then exits; `api` and `worker` wait for it |
| `db` | PostgreSQL 16 + pgvector — relational data and vectors |
| `redis` | Rate limiting (ephemeral, password-protected) |
| `ollama` / `ollama-init` | Local LLM + embedding server and model downloader (profile `local-models`) |

All app containers run read-only, as a non-root user, with every Linux capability dropped.

The backend is a modular monolith with strict layering and a documented security model —
see **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)**. Retrieval pipeline: **[docs/RETRIEVAL.md](docs/RETRIEVAL.md)**.

**Tech stack**

- **Backend** (`api/`): Python 3.12, FastAPI, SQLAlchemy 2 (async) + asyncpg, Alembic, pgvector, Redis, httpx.
- **Frontend** (`web/`): Vite, React, TypeScript, Tailwind CSS.
- All dependencies are permissively licensed (MIT / BSD / Apache-2.0).

---

## Configuration

Everything is configured in `.env` (created by `scripts/setup.sh`, template in [.env.example](.env.example)).

| Variable | Default | Purpose |
|---|---|---|
| `SECRET_KEY` | — *(required)* | Signs session tokens. |
| `ENCRYPTION_KEY` | — *(required)* | Encrypts provider API keys at rest. **Changing it makes stored provider keys unreadable.** |
| `POSTGRES_PASSWORD` | — *(required)* | Database password. |
| `REDIS_PASSWORD` | — *(required)* | Redis password. |
| `WEB_PORT` | `8080` | Port the UI and API are published on. |
| `COMPOSE_PROFILES` | `local-models,ocr` | `local-models` runs the bundled Ollama server, `ocr` the bundled reading model for document projects (about 150 MB of RAM). Remove a name to skip it. |
| `OLLAMA_BASE_URL` | `http://ollama:11434/v1` | Set empty (`OLLAMA_BASE_URL=`) when running without Ollama. |
| `LOCAL_CHAT_MODEL` | `qwen2.5:1.5b` | Chat model pulled and registered on first start. |
| `LOCAL_EMBEDDING_MODEL` | `qwen3-embedding:0.6b` | Embedding model pulled and registered on first start. |
| `WORKER_CONCURRENCY` | `2` | Parallel ingestion jobs per worker container. |
| `MAX_UPLOAD_MB` | `50` | Upload size limit. |
| `PUBLIC_API_CORS_ORIGINS` | *(empty)* | Browser origins allowed to call `/v1` directly, comma-separated (`*` = any). |
| `COOKIE_SECURE` | `auto` | Set `true` behind an HTTPS proxy that doesn't send `X-Forwarded-Proto`. |

**Roles**

| Role | Can |
|---|---|
| `viewer` | Use agents (playground), browse knowledge and models |
| `editor` | + create/edit knowledge bases, agents and API keys |
| `admin` | + manage models/providers, users and see the audit log |

**Production:** put the platform behind HTTPS (a reverse proxy such as Nginx, Caddy or Traefik that sets
`X-Forwarded-Proto`) so the session cookie is marked `Secure`. Scale out with
`docker compose up -d --scale api=3 --scale worker=2`.

---

## Using an agent from code

Create a key in the agent's **API** tab (`wb-…`), then use any OpenAI SDK:

```python
from openai import OpenAI

client = OpenAI(base_url="http://localhost:8080/v1", api_key="wb-…")
reply = client.chat.completions.create(model="agent", messages=[{"role": "user", "content": "Hello"}])
print(reply.choices[0].message.content)
```

Or the simple endpoint that keeps conversation state on the server:

```bash
curl http://localhost:8080/v1/chat -H "Authorization: Bearer wb-…" -H "Content-Type: application/json" \
  -d '{"message": "How many vacation days do I get?"}'
```

Full contract: **[docs/API.md](docs/API.md)**.

---

## Development

```bash
# 1. Backend stack, with the API also exposed on 127.0.0.1:8000 (interactive docs at /api/docs)
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build

# 2. Frontend with hot reload on http://localhost:5173
cd web && npm install && WORKBOOK_BACKEND_URL=http://localhost:8000 npm run dev
```

```bash
# Lint + unit + integration tests (throwaway Postgres)
docker compose -f docker-compose.yml -f docker-compose.test.yml run --rm api-test

# Frontend type-check
cd web && npm run typecheck

# New database migration after changing models (written to api/migrations/versions — review it)
docker compose -f docker-compose.yml -f docker-compose.test.yml run --rm api-test \
  sh -c "alembic upgrade head && alembic revision --autogenerate -m 'describe change'"
```

Code style, branching and pull requests: **[CONTRIBUTING.md](CONTRIBUTING.md)**.

---

## Project layout

```
.
├── api/                        Backend (FastAPI) — also the worker image
│   ├── src/workbook/
│   │   ├── core/               config, db, security, logging, rate limiting
│   │   ├── infrastructure/     LLM clients, extractors, chunking, storage, job queue
│   │   ├── modules/            identity · providers · knowledge · agents · chat · apikeys · audit · public_api
│   │   ├── worker/             ingestion worker entry point
│   │   └── main.py             app factory
│   ├── migrations/             Alembic migrations
│   └── tests/                  unit + integration tests
├── web/                        Frontend (React + Vite + Tailwind), served by nginx
│   └── src/                    pages · components · i18n (en / ar) · api client
├── docs/                       architecture, API, retrieval, design system, tutorial PDF
├── eval/retrieval/             retrieval evaluation corpus, gold set and runner
├── scripts/setup.sh            first-time setup (.env + start)
├── docker-compose.yml          production stack
├── docker-compose.dev.yml      dev overrides (exposes API on :8000)
├── docker-compose.test.yml     test runner with a throwaway database
└── .env.example                configuration template
```

---

## Everyday Docker commands

| Task | Command |
|---|---|
| Start / update after `git pull` | `docker compose up -d --build` |
| Status | `docker compose ps` |
| Logs | `docker compose logs -f api worker` |
| Stop (keep data) | `docker compose down` |
| Wipe **everything** incl. database, uploads and models | `docker compose down -v` |
| Pull another local model | from the UI (**Models → Download model**), or `docker compose exec ollama ollama pull llama3.2` |
| Database shell | `docker compose exec db psql -U workbook workbook` |
| Back up the database | `docker compose exec db pg_dump -U workbook workbook > backup.sql` |

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| `Set SECRET_KEY in .env` (or another variable) | You have no `.env` or a secret is empty — run `./scripts/setup.sh`. |
| `permission denied: ./scripts/setup.sh` | `chmod +x scripts/setup.sh` or run `bash scripts/setup.sh`. |
| `$'\r': command not found` | The file was checked out with Windows line endings. Clone inside WSL (not under `/mnt/c`), or run `git config --global core.autocrlf input` and clone again. |
| `Cannot connect to the Docker daemon` in WSL | Start Docker Desktop and enable *Settings → Resources → WSL integration* for your distro. |
| Port 8080 already in use | Set `WEB_PORT=8090` in `.env` and run `docker compose up -d`. |
| Chat says no model / embedding model is ready | The models are still downloading: `docker compose logs -f ollama-init`. |
| Documents stuck in *Processing* | `docker compose logs -f worker` — usually the embedding model isn't available yet. |

More in **[docs/GETTING_STARTED.md](docs/GETTING_STARTED.md)**.

---

## Documentation index

| Document | What's inside |
|---|---|
| [docs/GETTING_STARTED.md](docs/GETTING_STARTED.md) | Step-by-step install on Windows + WSL (Ubuntu) and Linux, in Arabic |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Git workflow, branches, tests, code style |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Backend layering, adding a feature, security model, scaling, operations |
| [docs/API.md](docs/API.md) | Console API (`/api`) and public agent API (`/v1`) contract |
| [docs/RETRIEVAL.md](docs/RETRIEVAL.md) | How files become searchable knowledge (RAG design) |
| [docs/DOCUMENTS.md](docs/DOCUMENTS.md) | Document classification and extraction: workflow, linking an OCR model, API, privacy |
| [docs/DESIGN.md](docs/DESIGN.md) | UI design system: tokens, components, layout |
| [docs/tutorial/Workbook-Tutorial-AR.pdf](docs/tutorial/Workbook-Tutorial-AR.pdf) | Illustrated end-user guide (Arabic) |
| [eval/retrieval/README.md](eval/retrieval/README.md) | Retrieval evaluation corpus and how to run it |
