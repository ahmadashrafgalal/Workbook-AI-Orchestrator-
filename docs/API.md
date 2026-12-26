# Workbook AI Orchestrator — API Contract

Two API surfaces, both served by the `api` service (FastAPI, port 8000) and exposed
through the `web` nginx container on the same origin:

- **Console API** — `/api/*` — used by the Workbook web UI. Auth: `Authorization: Bearer <access token>` (short-lived JWT) plus an httpOnly refresh cookie — see *Authentication* below.
- **Public API** — `/v1/*` — used by external apps to talk to an agent. Auth: `Authorization: Bearer wb-<agent api key>`.
  Document projects have their own keys (`wbd-…`) and endpoints under `/v1/documents` — see [DOCUMENTS.md](DOCUMENTS.md).

Conventions:
- IDs are UUID strings. Timestamps are ISO-8601 UTC strings.
- Lists return a plain JSON array (only `/api/audit` is paginated, via `limit`/`offset`).
- Request bodies reject unknown fields (422).
- Errors: HTTP 4xx/5xx with body `{"detail": "human readable message", "code": "machine_code"}`.
  Codes: `bad_request`, `validation_error` (422), `unauthorized` (401), `forbidden` (403), `not_found` (404),
  `conflict` (409), `payload_too_large` (413), `rate_limited` (429, with `Retry-After`), `upstream_error` (model provider failure), `no_reading_model` (409, no OCR model linked), `http_error`, `internal_error`.
- 401 = not authenticated (missing/expired access token or revoked session); 403 = authenticated but the role lacks the permission.

---

## Authentication (console)

- **Access token**: returned in the JSON body of login/setup/refresh; lifetime `expires_in` seconds (default 15 min).
  The web UI keeps it **in memory only** (never `localStorage`) and sends it as `Authorization: Bearer …`.
- **Refresh token**: set by the server as cookie `wb_refresh` — `HttpOnly`, `SameSite=Strict`, `Path=/api/auth`,
  `Secure` when served over HTTPS (`COOKIE_SECURE=auto|true|false`), lifetime `REFRESH_TOKEN_TTL_DAYS` (default 14).
  JavaScript never reads it. It is **rotated on every refresh**; replaying an already-rotated token revokes that session
  (audit action `auth.refresh_reuse_detected`).
- Calls that set the cookie (login, setup, refresh) must be same-origin with `credentials: 'same-origin'` (the default for `fetch`).
- UI flow:
  1. On load: `GET /api/setup`; if set up, `POST /api/auth/refresh` to restore the session (401 → show login).
  2. ~60 s before `expires_in` elapses: `POST /api/auth/refresh` proactively.
  3. Any 401 from an authenticated call: one refresh (concurrent refreshes share a single in-flight request, and are
     serialised across tabs with the Web Locks API), retry the call once, otherwise sign out.
  4. Sign out: `POST /api/auth/logout` (Bearer) → revokes the session and clears the cookie; then drop the in-memory token.
  5. Changing the password revokes **all** of the user's sessions (including the current one) → the UI signs out.
- Password policy (server): at least `PASSWORD_MIN_LENGTH` characters (default 10), mixing letters with digits or
  symbols, and not containing the email's local part.

### Roles & permissions
Endpoints check **permissions**, never roles. The signed-in user's permissions are returned as `user.permissions`
and the UI hides controls the user lacks.

| Permission | admin | editor | viewer |
|---|:-:|:-:|:-:|
| `users:manage` | ✓ | | |
| `providers:manage` | ✓ | | |
| `providers:view` | ✓ | ✓ | ✓ |
| `knowledge:manage` | ✓ | ✓ | |
| `knowledge:view` | ✓ | ✓ | ✓ |
| `documents:manage` | ✓ | ✓ | |
| `agents:manage` | ✓ | ✓ | |
| `agents:use` | ✓ | ✓ | ✓ |
| `api_keys:manage` | ✓ | ✓ | |
| `audit:view` | ✓ | | |

---

## Data shapes

```ts
type Role = "admin" | "editor" | "viewer"
type User = {
  id: string; name: string; email: string; role: Role;
  is_active: boolean; last_login_at: string | null; created_at: string
}
type Me = User & { permissions: string[] }   // e.g. ["agents:use", "knowledge:view", …]
type TokenResponse = { access_token: string; token_type: "bearer"; expires_in: number; user: Me }

type ProviderKind = "ollama" | "openai" | "gemini" | "openai_compatible" | "ocr_server"
type Provider = {
  id: string; name: string; kind: ProviderKind; base_url: string;
  has_api_key: boolean; model_count: number; created_at: string
}

type ModelType = "chat" | "embedding" | "rerank" | "ocr"   // "ocr" only on "ocr_server", and nothing else there
type Model = {
  id: string; provider_id: string; provider_name: string; provider_kind: ProviderKind;
  name: string;            // model id at the provider, e.g. "qwen2.5:1.5b"
  label: string;           // display name, e.g. "Qwen 2.5 1.5B"
  type: ModelType; created_at: string
}

type KnowledgeBase = {
  id: string; name: string; description: string;
  embedding_model_id: string | null; embedding_model_label: string | null; embedding_dimensions: number | null;
  chunk_size: number;            // 200..8000, default 1000
  chunk_overlap: number;         // 0..2000, default 150, clamped to chunk_size / 2
  document_count: number; chunk_count: number; created_at: string
}

type DocumentStatus = "queued" | "processing" | "ready" | "failed"
type Document = {
  id: string; knowledge_base_id: string; filename: string; content_type: string; size_bytes: number;
  status: DocumentStatus; error: string | null; chunk_count: number; created_at: string
}

type Citation = { document_id: string; filename: string; chunk_index: number; content: string; score: number }

type Agent = {
  id: string; name: string; description: string;
  instructions: string;          // system prompt
  model_id: string | null; model_label: string | null;
  temperature: number;           // 0..2, default 0.3
  max_tokens: number | null;     // 1..32000, null = model default
  top_k: number;                 // chunks to retrieve, 0..20, default 4
  welcome_message: string;
  knowledge_base_ids: string[];
  api_key_count: number; created_at: string; updated_at: string
}

type Conversation = { id: string; agent_id: string; title: string; source: "playground" | "api"; message_count: number; created_at: string }
type Message = {
  id: string; role: "user" | "assistant"; content: string; citations: Citation[];
  prompt_tokens: number; completion_tokens: number; latency_ms: number | null; created_at: string
}

type ApiKey = { id: string; name: string; prefix: string; expires_at: string | null; created_at: string; last_used_at: string | null }
type ApiKeyCreated = ApiKey & { key: string }   // full key ("wb-…"), shown ONCE

type Stats = {
  agents: number; knowledge_bases: number; documents: number; chat_models: number; embedding_models: number;
  conversations: number; api_conversations_7d: number;
  usage_7d: { day: string /* YYYY-MM-DD */; messages: number; tokens: number }[]   // assistant messages, last 7 days
}

type AuditEvent = {
  id: string; created_at: string; actor_id: string | null; actor_label: string; action: string;
  target_type: string | null; target_id: string | null; ip_address: string | null; details: object
}
```

---

## Console API (`/api`)

Permission needed is noted per section; reads of a resource need its `:view`/`:use` permission.

### Setup & auth
| Method | Path | Body | Returns |
|---|---|---|---|
| GET | `/api/setup` | – | `{ setup_done: boolean }` (no auth) |
| POST | `/api/setup` | `{ name, email, password }` | `TokenResponse` + sets `wb_refresh` — creates the first admin; 409 if already done |
| POST | `/api/auth/login` | `{ email, password }` | `TokenResponse` + sets `wb_refresh`; 401 on bad credentials |
| POST | `/api/auth/refresh` | – (cookie `wb_refresh`) | `TokenResponse` + rotates `wb_refresh`; 401 (and cookie cleared) if the session is gone |
| POST | `/api/auth/logout` | – (Bearer) | `204` — revokes the session, clears the cookie |
| GET | `/api/auth/me` | – | `Me` |
| POST | `/api/auth/password` | `{ current_password, new_password }` | `204` — revokes **all** of the user's sessions and clears the cookie; 422 if the current password is wrong or the new one is too weak |
| GET | `/api/stats` | – | `Stats` (`agents:use`) |

### Users (`users:manage`)
| Method | Path | Body | Returns |
|---|---|---|---|
| GET | `/api/users` | – | `User[]` |
| POST | `/api/users` | `{ name, email, password, role? }` (role defaults to `viewer`) | `201 User`; 409 if the email exists |
| PATCH | `/api/users/{id}` | `{ name?, role?, is_active? }` | `User`; 409 if it would demote/deactivate the last active admin; 403 if you remove your own admin access |
| DELETE | `/api/users/{id}` | – | `204`; 403 for your own account; 409 for the last admin |

### Audit log (`audit:view`)
| Method | Path | Query | Returns |
|---|---|---|---|
| GET | `/api/audit` | `limit` (1..500, default 100), `offset` (default 0), `action?` (exact match, e.g. `user.created`) | `AuditEvent[]`, newest first |

Recorded actions: `auth.login`, `auth.login_failed`, `auth.refresh_reuse_detected`, `setup.completed`, `user.created|updated|deleted|password_changed`,
`provider.created|updated|deleted|bootstrapped`, `model.added|removed|pull_started|deleted_from_server`,
`knowledge.created|deleted|documents_uploaded|document_deleted|ingest_document`, `agent.created|deleted`, `api_key.created|revoked`,
`documents.project_created|project_updated|project_deleted|files_uploaded|file_deleted|routing_changed|training_started|model_activated|model_deleted|result_reviewed`.

### Model providers & models (writes, test, remote-models and pull need `providers:manage`)
| Method | Path | Body | Returns |
|---|---|---|---|
| GET | `/api/provider-kinds` | – | `{ key, label, default_base_url, requires_api_key, can_manage_models }[]` |
| GET | `/api/providers` | – | `Provider[]` |
| POST | `/api/providers` | `{ name, kind, base_url?, api_key? }` | `Provider` — `base_url` defaults per kind (ollama → `http://ollama:11434/v1`, openai → `https://api.openai.com/v1`, gemini → `https://generativelanguage.googleapis.com/v1beta/openai`) |
| PATCH | `/api/providers/{id}` | `{ name?, base_url?, api_key? }` | `Provider` |
| DELETE | `/api/providers/{id}` | – | `204` (also deletes its models) |
| POST | `/api/providers/{id}/test` | – | `{ ok: boolean, message: string }` |
| GET | `/api/providers/{id}/remote-models` | – | `{ name: string }[]` — models the provider reports |
| POST | `/api/providers/{id}/pull` | `{ name, type?: "chat"\|"embedding", label? }` | **SSE stream** — Ollama only. Downloads the model into the running Ollama server (no restart). Events: `{"type":"progress","status":"pulling …","completed":123,"total":456}` (completed/total may be null), then `{"type":"done","model": Model \| null}` (model is registered when `type` was given) or `{"type":"error","message":"…"}` |
| DELETE | `/api/providers/{id}/local-models?name=<model>` | – | `204` — Ollama only. Deletes the model from the Ollama server's disk and removes it from Workbook. 409 if a knowledge base uses it |
| GET | `/api/models?type=chat\|embedding\|rerank\|ocr` | – | `Model[]` |
| POST | `/api/models` | `{ provider_id, name, label?, type }` | `Model` |
| PATCH | `/api/models/{id}` | `{ label }` | `Model` |
| DELETE | `/api/models/{id}` | – | `204` |

### Knowledge (writes need `knowledge:manage`)
| Method | Path | Body | Returns |
|---|---|---|---|
| GET | `/api/knowledge` | – | `KnowledgeBase[]` |
| POST | `/api/knowledge` | `{ name, description?, embedding_model_id, chunk_size?, chunk_overlap? }` | `KnowledgeBase` |
| GET | `/api/knowledge/{id}` | – | `KnowledgeBase` |
| PATCH | `/api/knowledge/{id}` | `{ name?, description? }` | `KnowledgeBase` |
| DELETE | `/api/knowledge/{id}` | – | `204` |
| GET | `/api/knowledge/{id}/documents` | – | `Document[]` (UI polls every 3s while any is queued/processing) |
| POST | `/api/knowledge/{id}/documents` | `multipart/form-data`, field `files` (1–20 files) | `201 Document[]` — accepted: .pdf .docx .txt .md .csv .json .html; max `MAX_UPLOAD_MB` (default 50) each, 413 otherwise |
| POST | `/api/knowledge/{id}/documents/{doc_id}/reindex` | – | `Document` (status back to `queued`) |
| DELETE | `/api/knowledge/{id}/documents/{doc_id}` | – | `204` |
| POST | `/api/knowledge/{id}/search` | `{ query, top_k? }` | `Citation[]` — retrieval test |

### Agents (reads and chat need `agents:use`; create/update/delete need `agents:manage`)
| Method | Path | Body | Returns |
|---|---|---|---|
| GET | `/api/agents` | – | `Agent[]` |
| POST | `/api/agents` | `{ name, description?, instructions?, model_id?, temperature?, max_tokens?, top_k?, welcome_message?, knowledge_base_ids? }` | `201 Agent` |
| GET | `/api/agents/{id}` | – | `Agent` |
| PATCH | `/api/agents/{id}` | any Agent writable field (`max_tokens: null` clears the limit, `model_id: null` unsets the model) | `Agent` |
| DELETE | `/api/agents/{id}` | – | `204` |

### Conversations (`agents:use`)
Users with `agents:manage` see every conversation of an agent; everyone else sees only their own.
| Method | Path | Body | Returns |
|---|---|---|---|
| POST | `/api/agents/{id}/chat` | `{ message, conversation_id? }` | **SSE stream** (see below) |
| GET | `/api/agents/{id}/conversations` | – | `Conversation[]` (newest first) |
| GET | `/api/conversations/{id}/messages` | – | `Message[]` |
| DELETE | `/api/conversations/{id}` | – | `204` |

### Document projects (`documents:manage`; keys need `api_keys:manage`)
All paths start with `/api/documents`. Concepts, limits and the public API: [DOCUMENTS.md](DOCUMENTS.md).

| Method | Path | Body / query | Returns |
|---|---|---|---|
| GET, POST | `/projects` | `?kind=` · `{ kind: "classification"\|"extraction", name, slug, description?, reading_model_id? }` | projects · `201` |
| GET, PATCH, DELETE | `/projects/{id}` | `{ name?, description?, reading_model_id?, min_confidence? }` | project; DELETE is 409 while a type links to it |
| GET, POST | `/projects/{id}/types` | `{ name }` | document types (classification) |
| PATCH, DELETE | `/projects/{id}/types/{type_id}` | `{ name?, min_confidence?, extraction_project_id? }` | type |
| GET, POST | `/projects/{id}/fields` | `{ name, kind, value_type?, columns? }` | fields (extraction) |
| PATCH, DELETE | `/projects/{id}/fields/{field_id}` | – | field |
| GET, POST, PATCH | `/projects/{id}/files` | multipart `files` (≤ 20), `doc_type_id?` · `{ file_ids, doc_type_id?, held_out? }` | files |
| DELETE | `/projects/{id}/files/{file_id}` | – | `204` |
| GET | `/projects/{id}/files/{file_id}/pages/{n}/image` | `?thumbnail=32..800` | image |
| GET | `/projects/{id}/files/{file_id}/pages/{n}/words` | – | recognised words, or `null` before reading |
| POST | `/projects/{id}/files/{file_id}/read` | – | `202`, reads the file in the background |
| GET, PUT | `/projects/{id}/files/{file_id}/labels` | `{ labels }` replaces all labels of the file | labels |
| GET | `/projects/{id}/readiness` | – | what is missing before training |
| POST | `/projects/{id}/models` | `{ name, description? }` | `202`, trains a new version |
| GET | `/models` | `?project_id=` | trained models with quality metrics |
| POST | `/models/{model_id}/activate` | – | model in use |
| DELETE | `/models/{model_id}` | – | `204`; 409 for the one in use |
| POST | `/models/{model_id}/runs` | multipart `file`, `workflow?`, `expected_type?`, `pages?`, `split?` | `202` test run |
| GET | `/projects/{id}/runs` | `?status=&limit=` | runs |
| GET, DELETE | `/projects/{id}/runs/{run_id}` | – | run with its `response` |
| POST | `/projects/{id}/runs/{run_id}/review` | `{ doc_type: string \| null }` (`null` rejects) | run |
| GET, POST, DELETE | `/projects/{id}/keys[/{key_id}]` | `{ name, expires_in_days? }` | as for agents, below |

### API keys (`api_keys:manage`, including listing)
| Method | Path | Body | Returns |
|---|---|---|---|
| GET | `/api/agents/{id}/keys` | – | `ApiKey[]` (revoked keys are not listed) |
| POST | `/api/agents/{id}/keys` | `{ name, expires_in_days? }` (1..3650; omit = never expires) | `201 ApiKeyCreated` — the full `key` is returned only here |
| DELETE | `/api/agents/{id}/keys/{key_id}` | – | `204` (revokes the key) |

#### Playground SSE stream
`Content-Type: text/event-stream`; each event is one line `data: <json>` followed by a blank line:
```
data: {"type":"meta","conversation_id":"…","citations":[Citation…]}
data: {"type":"delta","content":"partial text"}
data: {"type":"delta","content":" more"}
data: {"type":"done","message_id":"…","usage":{"prompt_tokens":123,"completion_tokens":45}}
```
On failure: `data: {"type":"error","message":"…"}` then the stream ends.
The UI reads it with `fetch` + `ReadableStream` (EventSource can't send the auth header).

---

## Public API (`/v1`) — per-agent API key

Base URL shown in the UI: `${window.location.origin}/v1`.

### OpenAI-compatible
`POST /v1/chat/completions` — standard OpenAI request (`messages`, `stream`, optional `temperature`).
`model` is optional/ignored: the key already identifies the agent. The agent's instructions and
knowledge retrieval are applied automatically. Streaming uses the standard OpenAI chunk format and ends with `data: [DONE]`.

`GET /v1/models` → `{ object: "list", data: [{ id: "<agent id>", object: "model", created: <unix>, owned_by: "workbook", name: "<agent name>" }] }`

### Simple chat
`POST /v1/chat` `{ message, conversation_id?, stream? }`
→ `{ answer, conversation_id, message_id, citations, usage: { prompt_tokens, completion_tokens } }`
With `stream: true` the response is the same SSE format as the playground.

Examples (the UI's API tab shows these with the real base URL and agent):
```bash
curl $BASE/v1/chat -H "Authorization: Bearer wb-…" -H "Content-Type: application/json" \
  -d '{"message":"Hello"}'
```
```python
from openai import OpenAI
client = OpenAI(base_url=f"{BASE}/v1", api_key="wb-…")
r = client.chat.completions.create(model="agent", messages=[{"role":"user","content":"Hello"}])
print(r.choices[0].message.content)
```
