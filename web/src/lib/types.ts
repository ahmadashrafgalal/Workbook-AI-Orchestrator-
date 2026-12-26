// Data shapes — mirrors docs/API.md exactly.

export type Role = 'admin' | 'editor' | 'viewer'
export const ROLES: Role[] = ['admin', 'editor', 'viewer']

/** Permission strings granted by the server (`identity/permissions.py`). */
export type Permission =
  | 'users:manage'
  | 'providers:manage'
  | 'providers:view'
  | 'knowledge:manage'
  | 'knowledge:view'
  | 'documents:manage'
  | 'agents:manage'
  | 'agents:use'
  | 'api_keys:manage'
  | 'audit:view'

export type User = {
  id: string
  name: string
  email: string
  role: Role
  is_active: boolean
  last_login_at: string | null
  created_at: string
}

/** The signed-in user, as returned by login/setup/refresh and `GET /api/auth/me`. */
export type Me = User & { permissions: Permission[] }

export type ProviderKind = 'ollama' | 'openai' | 'gemini' | 'openai_compatible' | 'ocr_server'
export type Provider = {
  id: string
  name: string
  kind: ProviderKind
  base_url: string
  has_api_key: boolean
  model_count: number
  created_at: string
}

export type ModelType = 'chat' | 'embedding' | 'rerank' | 'ocr'
export type Model = {
  id: string
  provider_id: string
  provider_name: string
  provider_kind: ProviderKind
  name: string
  label: string
  type: ModelType
  created_at: string
}

export type KnowledgeBase = {
  id: string
  name: string
  description: string
  embedding_model_id: string | null
  embedding_model_label: string | null
  embedding_dimensions: number | null
  chunk_size: number
  chunk_overlap: number
  document_count: number
  chunk_count: number
  created_at: string
}

export type DocumentStatus = 'queued' | 'processing' | 'ready' | 'failed'
export type KbDocument = {
  id: string
  knowledge_base_id: string
  filename: string
  content_type: string
  size_bytes: number
  status: DocumentStatus
  error: string | null
  chunk_count: number
  created_at: string
}

export type Citation = {
  document_id: string
  filename: string
  chunk_index: number
  /** The passage given to the model: the whole section when available. */
  content: string
  score: number
  /** Heading path, e.g. "Leave › Annual leave". */
  section?: string | null
  /** The exact passage that matched, when it differs from `content`. */
  snippet?: string | null
  matched_by?: MatchSource[]
  page?: number | null
}

export type MatchSource = 'semantic' | 'keyword' | 'reference' | 'amendment'
export type RetrievalMode = 'hybrid' | 'semantic' | 'keyword'

export type SearchOut = {
  query: string
  rewritten_query: string | null
  mode: RetrievalMode
  reranked: boolean
  results: Citation[]
}

export type Agent = {
  id: string
  name: string
  description: string
  instructions: string
  model_id: string | null
  model_label: string | null
  temperature: number
  max_tokens: number | null
  top_k: number
  welcome_message: string
  knowledge_base_ids: string[]
  retrieval_mode: RetrievalMode
  /** null = automatic. */
  score_threshold: number | null
  rerank_model_id: string | null
  rerank_model_label: string | null
  query_rewrite: boolean
  api_key_count: number
  created_at: string
  updated_at: string
}

export type AgentWritable = Partial<
  Pick<
    Agent,
    | 'name'
    | 'description'
    | 'instructions'
    | 'model_id'
    | 'temperature'
    | 'max_tokens'
    | 'top_k'
    | 'welcome_message'
    | 'knowledge_base_ids'
    | 'retrieval_mode'
    | 'score_threshold'
    | 'rerank_model_id'
    | 'query_rewrite'
  >
>

export type Conversation = {
  id: string
  agent_id: string
  title: string
  source: 'playground' | 'api'
  message_count: number
  created_at: string
}

export type Message = {
  id: string
  role: 'user' | 'assistant'
  content: string
  citations: Citation[]
  prompt_tokens: number
  completion_tokens: number
  latency_ms: number | null
  created_at: string
}

export type ApiKey = {
  id: string
  name: string
  prefix: string
  expires_at: string | null
  created_at: string
  last_used_at: string | null
}
export type ApiKeyCreated = ApiKey & { key: string }

export type Stats = {
  agents: number
  knowledge_bases: number
  documents: number
  chat_models: number
  embedding_models: number
  conversations: number
  api_conversations_7d: number
  usage_7d: { day: string; messages: number; tokens: number }[]
}

/** Response of `POST /api/auth/login`, `POST /api/setup` and `POST /api/auth/refresh`. */
export type TokenResponse = {
  access_token: string
  token_type: 'bearer'
  /** Access-token lifetime in seconds. */
  expires_in: number
  user: Me
}

export type AuditEvent = {
  id: string
  created_at: string
  actor_id: string | null
  actor_label: string
  action: string
  target_type: string | null
  target_id: string | null
  ip_address: string | null
  details: Record<string, unknown>
}

export type StreamEvent =
  | { type: 'meta'; conversation_id: string; citations: Citation[] }
  | { type: 'delta'; content: string }
  | { type: 'done'; message_id: string; usage?: { prompt_tokens: number; completion_tokens: number } }
  | { type: 'error'; message: string }

/** Events of `POST /api/providers/{id}/pull` (Ollama only). */
export type PullEvent =
  | { type: 'progress'; status: string; completed: number | null; total: number | null }
  | { type: 'done'; model: Model | null }
  | { type: 'error'; message: string }
