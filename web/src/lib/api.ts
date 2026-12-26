import type { Me, StreamEvent, TokenResponse } from './types'

/*
 * Session model
 * -------------
 * - The short-lived access token lives in this module only (never in localStorage).
 * - The refresh token is an httpOnly cookie (`wb_refresh`, path `/api/auth`) set by the server;
 *   JavaScript never sees it. `POST /api/auth/refresh` exchanges it for a new access token.
 * - On a 401 from an authenticated call we refresh once (concurrent refreshes share one
 *   in-flight promise) and retry the call once; if that fails the session is over.
 * - A refresh is also scheduled ~60s before the access token expires.
 */

// Older builds kept the access token in localStorage; remove any leftover copy.
try {
  localStorage.removeItem('wb.token')
} catch {
  /* storage unavailable */
}

let accessToken: string | null = null
let refreshTimer: ReturnType<typeof setTimeout> | undefined
let refreshInFlight: Promise<RefreshResult> | null = null

export type RefreshResult = 'ok' | 'unauthorized' | 'error'

type SessionListener = (user: Me | null) => void
const listeners = new Set<SessionListener>()

/** Subscribe to session changes: the user after login/refresh, `null` when the session ends. */
export function subscribeSession(listener: SessionListener): () => void {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}

function emit(user: Me | null) {
  for (const listener of listeners) listener(user)
}

function scheduleRefresh(expiresIn: number) {
  clearTimeout(refreshTimer)
  const seconds = Math.max(10, expiresIn - 60)
  refreshTimer = setTimeout(() => void proactiveRefresh(), seconds * 1000)
}

async function proactiveRefresh() {
  if (!accessToken) return
  const result = await refreshSession()
  if (result === 'unauthorized') expireSession()
  else if (result === 'error' && accessToken) {
    // Transient failure (network/5xx): try again shortly while the current token is still valid.
    refreshTimer = setTimeout(() => void proactiveRefresh(), 30_000)
  }
}

function setSession(res: TokenResponse): Me {
  accessToken = res.access_token
  scheduleRefresh(res.expires_in)
  emit(res.user)
  return res.user
}

/** Drop the in-memory session without notifying listeners. */
export function clearSession() {
  accessToken = null
  clearTimeout(refreshTimer)
  refreshTimer = undefined
}

/** The session is gone (refresh rejected): clear it and tell the app. */
function expireSession() {
  clearSession()
  emit(null)
}

/** Serialise refreshes across browser tabs: they share the rotating refresh cookie. */
function withRefreshLock<T>(fn: () => Promise<T>): Promise<T> {
  if (typeof navigator !== 'undefined' && 'locks' in navigator && navigator.locks) {
    return navigator.locks.request('wb-auth-refresh', fn)
  }
  return fn()
}

async function doRefresh(): Promise<RefreshResult> {
  let res: Response
  try {
    res = await fetch('/api/auth/refresh', {
      method: 'POST',
      credentials: 'same-origin',
      headers: { Accept: 'application/json' },
    })
  } catch {
    return 'error'
  }
  if (res.status === 401) return 'unauthorized'
  if (!res.ok) return 'error'
  try {
    setSession((await res.json()) as TokenResponse)
    return 'ok'
  } catch {
    return 'error'
  }
}

/** Exchange the refresh cookie for a new access token. Concurrent callers share one request. */
export function refreshSession(): Promise<RefreshResult> {
  if (!refreshInFlight) {
    refreshInFlight = withRefreshLock(doRefresh).finally(() => {
      refreshInFlight = null
    })
  }
  return refreshInFlight
}

export class ApiError extends Error {
  status: number
  code: string | null
  constructor(status: number, message: string, code: string | null = null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
  }
}

/** Paths where a 401 means "bad credentials / no session" rather than "access token expired". */
const NO_REFRESH_PATHS = ['/api/auth/login', '/api/auth/refresh', '/api/setup']

async function toApiError(res: Response): Promise<ApiError> {
  let message = res.statusText || `HTTP ${res.status}`
  let code: string | null = null
  try {
    const body: unknown = await res.json()
    if (body && typeof body === 'object') {
      const b = body as { detail?: unknown; code?: unknown }
      if (typeof b.code === 'string') code = b.code
      if (typeof b.detail === 'string') message = b.detail
      else if (Array.isArray(b.detail)) {
        message = b.detail
          .map((d) => (d && typeof d === 'object' && 'msg' in d ? String(d.msg) : String(d)))
          .join('; ')
      } else if (b.detail !== undefined) message = JSON.stringify(b.detail)
    }
  } catch {
    /* not JSON */
  }
  return new ApiError(res.status, message, code)
}

async function send(path: string, init: RequestInit): Promise<Response> {
  const headers = new Headers(init.headers)
  if (accessToken) headers.set('Authorization', `Bearer ${accessToken}`)
  try {
    return await fetch(path, { ...init, headers, credentials: 'same-origin' })
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') throw err
    throw new ApiError(0, 'Network error — the server could not be reached.')
  }
}

/** fetch() with the access token, one refresh-and-retry on 401, and logout if that fails. */
async function authedFetch(path: string, init: RequestInit): Promise<Response> {
  let res = await send(path, init)
  if (res.status !== 401 || NO_REFRESH_PATHS.some((p) => path.startsWith(p))) return res
  const result = await refreshSession()
  if (result === 'ok') res = await send(path, init)
  if (res.status === 401) expireSession()
  return res
}

type RequestOptions = {
  method?: 'GET' | 'POST' | 'PATCH' | 'DELETE' | 'PUT'
  body?: unknown
  signal?: AbortSignal
}

function buildInit(opts: RequestOptions): RequestInit {
  const headers: Record<string, string> = { Accept: 'application/json' }
  let body: BodyInit | undefined
  if (opts.body instanceof FormData) {
    body = opts.body
  } else if (opts.body !== undefined) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(opts.body)
  }
  return { method: opts.method ?? (body ? 'POST' : 'GET'), headers, body, signal: opts.signal }
}

export async function request<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const res = await authedFetch(path, buildInit(opts))
  if (!res.ok) throw await toApiError(res)
  if (res.status === 204) return undefined as T
  const text = await res.text()
  return (text ? JSON.parse(text) : undefined) as T
}

async function requestBlob(path: string, signal?: AbortSignal): Promise<Blob> {
  const res = await authedFetch(path, { signal })
  if (!res.ok) throw await toApiError(res)
  return res.blob()
}

export const api = {
  /** Binary content that needs the access token, e.g. page images. */
  blob: requestBlob,
  get: <T>(path: string, signal?: AbortSignal) => request<T>(path, { signal }),
  post: <T>(path: string, body?: unknown) => request<T>(path, { method: 'POST', body: body ?? {} }),
  put: <T>(path: string, body: unknown) => request<T>(path, { method: 'PUT', body }),
  patch: <T>(path: string, body: unknown) => request<T>(path, { method: 'PATCH', body }),
  del: (path: string) => request<void>(path, { method: 'DELETE' }),
  upload: <T>(path: string, form: FormData) => request<T>(path, { method: 'POST', body: form }),
}

/** Console authentication calls. Each successful one updates the in-memory session. */
export const authApi = {
  login: async (email: string, password: string): Promise<Me> =>
    setSession(await request<TokenResponse>('/api/auth/login', { method: 'POST', body: { email, password } })),

  setup: async (name: string, email: string, password: string): Promise<Me> =>
    setSession(await request<TokenResponse>('/api/setup', { method: 'POST', body: { name, email, password } })),

  /** Ends the server session (revokes the refresh cookie), then forgets the access token. */
  logout: async (): Promise<void> => {
    try {
      if (accessToken) await request<void>('/api/auth/logout', { method: 'POST' })
    } catch {
      /* the local session is cleared regardless */
    } finally {
      clearSession()
    }
  },

  /** On success the server revokes every session of the user, including this one. */
  changePassword: async (currentPassword: string, newPassword: string): Promise<void> => {
    await request<void>('/api/auth/password', {
      method: 'POST',
      body: { current_password: currentPassword, new_password: newPassword },
    })
    clearSession()
  },
}

/**
 * POST a JSON body and consume the `data: <json>\n\n` server-sent-event stream
 * described in docs/API.md (playground chat, model pulls). Calls `onEvent` for each parsed event.
 */
export async function streamSSE<E = StreamEvent>(
  path: string,
  body: unknown,
  onEvent: (event: E) => void,
  signal: AbortSignal,
): Promise<void> {
  const res = await authedFetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
    body: JSON.stringify(body),
    signal,
  })
  if (!res.ok) throw await toApiError(res)
  if (!res.body) throw new ApiError(0, 'Streaming is not supported by this browser.')

  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''

  const flushBlock = (block: string) => {
    const dataLines = block
      .split('\n')
      .filter((line) => line.startsWith('data:'))
      .map((line) => line.slice(5).replace(/^ /, ''))
    if (dataLines.length === 0) return
    const payload = dataLines.join('\n').trim()
    if (!payload || payload === '[DONE]') return
    try {
      onEvent(JSON.parse(payload) as E)
    } catch {
      /* ignore malformed frame */
    }
  }

  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += value.replace(/\r\n/g, '\n')
    let idx: number
    while ((idx = buffer.indexOf('\n\n')) !== -1) {
      flushBlock(buffer.slice(0, idx))
      buffer = buffer.slice(idx + 2)
    }
  }
  if (buffer.trim()) flushBlock(buffer)
}
