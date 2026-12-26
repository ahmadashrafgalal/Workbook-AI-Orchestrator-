import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  BrainCircuit,
  Cpu,
  Download,
  Gem,
  HardDrive,
  KeyRound,
  Layers,
  MessageSquare,
  Pencil,
  Plug,
  PlugZap,
  Plus,
  ScanText,
  Sparkles,
  Trash2,
  ListOrdered,
} from 'lucide-react'
import { useI18n } from '../i18n'
import { useAuth } from '../context/auth'
import { useApi } from '../lib/useApi'
import { api } from '../lib/api'
import type { Model, ModelType, Provider, ProviderKind } from '../lib/types'
import { cn, errorMessage, fmt } from '../lib/utils'
import { PageHeader } from '../components/ui/PageHeader'
import { Button } from '../components/ui/Button'
import { Badge } from '../components/ui/Badge'
import { Card } from '../components/ui/Card'
import { Skeleton } from '../components/ui/Spinner'
import { EmptyState, ErrorState } from '../components/ui/EmptyState'
import { Modal } from '../components/ui/Modal'
import { ConfirmDialog } from '../components/ui/ConfirmDialog'
import { Field, Input } from '../components/ui/Field'
import { Combobox } from '../components/ui/Combobox'
import { Segmented } from '../components/ui/Tabs'
import { useToast } from '../components/ui/Toast'
import { PullModelModal, PullProgress, pullPercent, usePulls, type PullState } from '../components/models/ModelPull'

const KINDS: ProviderKind[] = ['ollama', 'openai', 'gemini', 'openai_compatible', 'ocr_server']

const DEFAULT_BASE_URL: Record<ProviderKind, string> = {
  ollama: 'http://ollama:11434/v1',
  openai: 'https://api.openai.com/v1',
  gemini: 'https://generativelanguage.googleapis.com/v1beta/openai',
  openai_compatible: '',
  ocr_server: '',
}

const DEFAULT_NAME: Record<ProviderKind, string> = {
  ollama: 'Ollama',
  openai: 'OpenAI',
  gemini: 'Google Gemini',
  openai_compatible: '',
  ocr_server: '',
}

const kindIcon: Record<ProviderKind, typeof Cpu> = {
  ollama: Cpu,
  openai: Sparkles,
  gemini: Gem,
  openai_compatible: Plug,
  ocr_server: ScanText,
}

/** Neutral provider glyph: structure comes from the border, not a tinted tile. */
export function KindIcon({ kind, className }: { kind: ProviderKind; className?: string }) {
  const Icon = kindIcon[kind] ?? Plug
  return (
    <span
      className={cn(
        'flex size-8 shrink-0 items-center justify-center rounded-[8px] border border-line bg-surface-2 text-fg-2 dark:bg-surface-3/60',
        className,
      )}
      aria-hidden="true"
    >
      <Icon className="size-4" />
    </span>
  )
}

export function ModelsPage() {
  const { t } = useI18n()
  const { can } = useAuth()
  const canManage = can('providers:manage')
  const toast = useToast()
  const providers = useApi<Provider[]>('/api/providers')
  const models = useApi<Model[]>('/api/models')

  const [providerModal, setProviderModal] = useState<{ mode: 'create' } | { mode: 'edit'; provider: Provider } | null>(null)
  const [addModelFor, setAddModelFor] = useState<Provider | null>(null)
  const [providerToDelete, setProviderToDelete] = useState<Provider | null>(null)
  const [modelToDelete, setModelToDelete] = useState<Model | null>(null)
  const [serverModelToDelete, setServerModelToDelete] = useState<Model | null>(null)
  const [pullFor, setPullFor] = useState<Provider | null>(null)

  const reloadAll = useCallback(() => {
    void providers.reload()
    void models.reload()
  }, [providers.reload, models.reload])

  const { pulls, start: startPull, cancel: cancelPull, clear: clearPull } = usePulls(reloadAll)

  const openPull = (p: Provider) => {
    // A finished/failed pull is cleared so the form shows again.
    if (pulls[p.id] && pulls[p.id]?.phase !== 'running') clearPull(p.id)
    setPullFor(p)
  }

  const modelsByProvider = useMemo(() => {
    const map = new Map<string, Model[]>()
    for (const m of models.data ?? []) {
      const list = map.get(m.provider_id) ?? []
      list.push(m)
      map.set(m.provider_id, list)
    }
    for (const list of map.values()) list.sort((a, b) => a.type.localeCompare(b.type) || a.label.localeCompare(b.label))
    return map
  }, [models.data])

  const deleteProvider = async () => {
    if (!providerToDelete) return
    try {
      await api.del(`/api/providers/${providerToDelete.id}`)
      toast.success(t.common.deleted)
      reloadAll()
    } catch (err) {
      toast.error(t.common.somethingWrong, errorMessage(err))
      throw err
    }
  }

  const deleteModel = async () => {
    if (!modelToDelete) return
    try {
      await api.del(`/api/models/${modelToDelete.id}`)
      toast.success(t.common.deleted)
      reloadAll()
    } catch (err) {
      toast.error(t.common.somethingWrong, errorMessage(err))
      throw err
    }
  }

  const deleteFromServer = async () => {
    const m = serverModelToDelete
    if (!m) return
    try {
      await api.del(`/api/providers/${m.provider_id}/local-models?name=${encodeURIComponent(m.name)}`)
      toast.success(t.models.deletedFromServer)
      reloadAll()
    } catch (err) {
      toast.error(t.common.somethingWrong, errorMessage(err))
      throw err
    }
  }

  const list = providers.data ?? []

  return (
    <div>
      <PageHeader
        title={t.models.title}
        description={t.models.subtitle}
        actions={
          canManage ? (
            <Button icon={<Plus />} onClick={() => setProviderModal({ mode: 'create' })}>
              {t.models.addProvider}
            </Button>
          ) : undefined
        }
      />

      {providers.loading && !providers.data ? (
        <div className="space-y-4" aria-busy="true">
          {[0, 1].map((i) => (
            <Card key={i} className="overflow-hidden">
              <div className="flex items-center gap-4 px-5 py-4">
                <Skeleton className="size-8 rounded-[8px]" />
                <div className="flex-1 space-y-2">
                  <Skeleton className="h-3.5 w-48" />
                  <Skeleton className="h-3 w-72 max-w-full" />
                </div>
              </div>
              <div className="divide-y divide-line border-t border-line">
                {[0, 1].map((j) => (
                  <div key={j} className="flex h-12 items-center gap-6 px-5">
                    <Skeleton className="h-3.5 w-40" />
                    <Skeleton className="h-3 w-32 max-sm:hidden" />
                    <Skeleton className="ms-auto h-5 w-16" />
                  </div>
                ))}
              </div>
            </Card>
          ))}
        </div>
      ) : providers.error ? (
        <ErrorState message={providers.error} onRetry={providers.reload} retryLabel={t.common.retry} />
      ) : list.length === 0 ? (
        <EmptyState
          icon={<BrainCircuit />}
          title={t.models.noProviders}
          description={canManage ? t.models.noProvidersDesc : t.models.noProvidersMember}
          action={
            canManage ? (
              <Button icon={<Plus />} onClick={() => setProviderModal({ mode: 'create' })}>
                {t.models.addProvider}
              </Button>
            ) : undefined
          }
        />
      ) : (
        <div className="space-y-4">
          {list.map((p) => (
            <ProviderCard
              key={p.id}
              provider={p}
              models={modelsByProvider.get(p.id) ?? []}
              modelsLoading={models.loading && !models.data}
              canManage={canManage}
              onEdit={() => setProviderModal({ mode: 'edit', provider: p })}
              onDelete={() => setProviderToDelete(p)}
              onAddModel={() => setAddModelFor(p)}
              onDeleteModel={setModelToDelete}
              onDeleteFromServer={setServerModelToDelete}
              pull={pulls[p.id]}
              onPull={() => openPull(p)}
            />
          ))}
        </div>
      )}

      <ProviderModal state={providerModal} onClose={() => setProviderModal(null)} onSaved={reloadAll} />
      <AddModelModal provider={addModelFor} onClose={() => setAddModelFor(null)} onAdded={reloadAll} />
      <PullModelModal
        provider={pullFor}
        pull={pullFor ? pulls[pullFor.id] : undefined}
        onClose={() => setPullFor(null)}
        onStart={(p, body) => void startPull(p, body)}
        onCancel={cancelPull}
        onReset={clearPull}
      />
      <ConfirmDialog
        open={serverModelToDelete !== null}
        onClose={() => setServerModelToDelete(null)}
        onConfirm={deleteFromServer}
        title={t.models.deleteFromServerTitle}
        description={
          serverModelToDelete ? fmt(t.models.deleteFromServerDesc, { name: serverModelToDelete.name }) : undefined
        }
        confirmLabel={t.models.deleteFromServer}
      />

      <ConfirmDialog
        open={providerToDelete !== null}
        onClose={() => setProviderToDelete(null)}
        onConfirm={deleteProvider}
        title={t.models.deleteProviderTitle}
        description={providerToDelete ? fmt(t.models.deleteProviderDesc, { name: providerToDelete.name }) : undefined}
      />
      <ConfirmDialog
        open={modelToDelete !== null}
        onClose={() => setModelToDelete(null)}
        onConfirm={deleteModel}
        title={t.models.deleteModelTitle}
        description={modelToDelete ? fmt(t.models.deleteModelDesc, { name: modelToDelete.label || modelToDelete.name }) : undefined}
      />
    </div>
  )
}

function ProviderCard({
  provider: p,
  models,
  modelsLoading,
  canManage,
  onEdit,
  onDelete,
  onAddModel,
  onDeleteModel,
  onDeleteFromServer,
  pull,
  onPull,
}: {
  provider: Provider
  models: Model[]
  modelsLoading: boolean
  canManage: boolean
  onEdit: () => void
  onDelete: () => void
  onAddModel: () => void
  onDeleteModel: (m: Model) => void
  onDeleteFromServer: (m: Model) => void
  pull: PullState | undefined
  onPull: () => void
}) {
  const { t } = useI18n()
  const toast = useToast()
  const [testing, setTesting] = useState(false)
  const [result, setResult] = useState<{ ok: boolean; message: string } | null>(null)

  const test = async () => {
    setTesting(true)
    setResult(null)
    try {
      const res = await api.post<{ ok: boolean; message: string }>(`/api/providers/${p.id}/test`)
      setResult(res)
      if (res.ok) toast.success(t.models.connectionOk, res.message || undefined)
      else toast.error(t.models.connectionFailed, res.message || undefined)
    } catch (err) {
      setResult({ ok: false, message: errorMessage(err) })
      toast.error(t.models.connectionFailed, errorMessage(err))
    } finally {
      setTesting(false)
    }
  }

  const connection = testing
    ? { tone: 'info' as const, label: t.models.testing, pulse: true }
    : result === null
      ? { tone: 'neutral' as const, label: t.models.notTested, pulse: false }
      : result.ok
        ? { tone: 'success' as const, label: t.models.connected, pulse: false }
        : { tone: 'danger' as const, label: t.models.connectionFailed, pulse: false }

  return (
    <Card className="overflow-hidden">
      <div className="flex flex-wrap items-start gap-x-4 gap-y-3 px-5 py-4">
        <KindIcon kind={p.kind} />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="truncate text-[14px] font-semibold text-fg" dir="auto">
              {p.name}
            </h2>
            <Badge>{t.models.kinds[p.kind]}</Badge>
            {p.kind !== 'ollama' && (p.has_api_key || p.kind !== 'ocr_server') && (
              <Badge tone={p.has_api_key ? 'neutral' : 'warning'} icon={<KeyRound />}>
                {p.has_api_key ? t.models.apiKeySet : t.models.apiKeyMissing}
              </Badge>
            )}
            <Badge
              tone={connection.tone}
              dot
              title={result?.message || undefined}
              className={cn(connection.pulse && '[&>.dot]:animate-pulse')}
            >
              {connection.label}
            </Badge>
          </div>
          <p className="mt-1 truncate font-mono text-[12px] text-muted" title={p.base_url}>
            <bdi dir="ltr">{p.base_url}</bdi>
          </p>
          {result && result.message && (
            <p
              className={cn('mt-1 truncate text-[12.5px]', result.ok ? 'text-muted' : 'text-red-600 dark:text-red-400')}
              title={result.message}
              dir="auto"
            >
              {result.message}
            </p>
          )}
        </div>
        {canManage && (
          <div className="flex flex-wrap items-center gap-1.5">
            {p.kind === 'ollama' && (
              <Button variant="secondary" size="sm" icon={<Download />} onClick={onPull}>
                {t.models.pull.button}
              </Button>
            )}
            <Button variant="secondary" size="sm" loading={testing} icon={<PlugZap />} onClick={test}>
              {testing ? t.models.testing : t.models.testConnection}
            </Button>
            <Button variant="ghost" size="icon-sm" onClick={onEdit} aria-label={t.models.editProvider} title={t.models.editProvider}>
              <Pencil />
            </Button>
            <Button
              variant="ghost"
              size="icon-sm"
              onClick={onDelete}
              aria-label={t.common.delete}
              title={t.common.delete}
              className="hover:text-red-600 dark:hover:text-red-400"
            >
              <Trash2 />
            </Button>
          </div>
        )}
      </div>

      {pull?.phase === 'running' && (
        <button
          type="button"
          onClick={onPull}
          className="block w-full border-t border-line bg-surface-2/50 px-5 py-2.5 text-start transition-colors outline-none hover:bg-surface-2 focus-visible:bg-surface-2"
        >
          <div className="mb-1.5 flex items-center gap-2 text-[12.5px] font-medium text-fg">
            <Download className="size-3.5 animate-pulse text-muted" />
            <span className="min-w-0 truncate">
              {fmt(t.models.pull.inProgress, {
                name: pull.name,
                percent: pullPercent(pull)?.toFixed(0).concat('%') ?? '…',
              })}
            </span>
          </div>
          <PullProgress pull={pull} compact />
        </button>
      )}

      <div className="border-t border-line">
        {modelsLoading ? (
          <div className="divide-y divide-line">
            {[0, 1].map((i) => (
              <div key={i} className="flex h-12 items-center gap-6 px-5">
                <Skeleton className="h-3.5 w-40" />
                <Skeleton className="h-3 w-32 max-sm:hidden" />
                <Skeleton className="ms-auto h-5 w-16" />
              </div>
            ))}
          </div>
        ) : models.length === 0 ? (
          <div className="flex flex-wrap items-center justify-between gap-3 bg-surface-2/40 px-5 py-3">
            <p className="text-[13px] text-muted">{t.models.noModels}</p>
            {canManage && (
              <Button variant="secondary" size="sm" icon={<Plus />} onClick={onAddModel}>
                {t.models.addModel}
              </Button>
            )}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="wb-table">
              <thead>
                <tr>
                  <th className="ps-5">
                    {t.models.colModel}
                    <span className="ms-1.5 font-normal text-subtle tabular-nums">{models.length}</span>
                  </th>
                  <th className="max-sm:hidden">{t.models.colModelId}</th>
                  <th>{t.models.type}</th>
                  <th className="w-0 pe-3 text-end">
                    {canManage ? (
                      <Button variant="ghost" size="sm" icon={<Plus />} onClick={onAddModel} className="-me-1">
                        {t.models.addModel}
                      </Button>
                    ) : (
                      <span className="sr-only">{t.common.actions}</span>
                    )}
                  </th>
                </tr>
              </thead>
              <tbody>
                {models.map((m) => (
                  <tr key={m.id} className="group">
                    <td className="w-[45%] max-w-0 ps-5">
                      <span className="block truncate font-medium text-fg" dir="auto" title={m.label || m.name}>
                        {m.label || m.name}
                      </span>
                    </td>
                    <td className="w-[40%] max-w-0 max-sm:hidden">
                      <span className="block truncate font-mono text-[12px] text-muted" title={m.name}>
                        <bdi dir="ltr">{m.name}</bdi>
                      </span>
                    </td>
                    <td className="whitespace-nowrap">
                      <Badge icon={m.type === 'chat' ? <MessageSquare /> : m.type === 'rerank' ? <ListOrdered /> : m.type === 'ocr' ? <ScanText /> : <Layers />}>{t.models.types[m.type]}</Badge>
                    </td>
                    <td className="pe-3 whitespace-nowrap">
                      {canManage && (
                        <div className="flex items-center justify-end gap-0.5 opacity-70 transition-opacity group-hover:opacity-100 focus-within:opacity-100">
                          {p.kind === 'ollama' && (
                            <Button
                              variant="ghost"
                              size="icon-sm"
                              onClick={() => onDeleteFromServer(m)}
                              aria-label={t.models.deleteFromServer}
                              title={t.models.deleteFromServer}
                              className="hover:text-red-600 dark:hover:text-red-400"
                            >
                              <HardDrive />
                            </Button>
                          )}
                          <Button
                            variant="ghost"
                            size="icon-sm"
                            onClick={() => onDeleteModel(m)}
                            aria-label={t.common.delete}
                            title={t.common.delete}
                            className="hover:text-red-600 dark:hover:text-red-400"
                          >
                            <Trash2 />
                          </Button>
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </Card>
  )
}

function ProviderModal({
  state,
  onClose,
  onSaved,
}: {
  state: { mode: 'create' } | { mode: 'edit'; provider: Provider } | null
  onClose: () => void
  onSaved: () => void
}) {
  const { t } = useI18n()
  const toast = useToast()
  const editing = state?.mode === 'edit' ? state.provider : null
  const [kind, setKind] = useState<ProviderKind>('ollama')
  const [name, setName] = useState('')
  const [baseUrl, setBaseUrl] = useState('')
  const [apiKey, setApiKey] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!state) return
    setBusy(false)
    setApiKey('')
    if (state.mode === 'edit') {
      setKind(state.provider.kind)
      setName(state.provider.name)
      setBaseUrl(state.provider.base_url)
    } else {
      setKind('ollama')
      setName(DEFAULT_NAME.ollama)
      setBaseUrl(DEFAULT_BASE_URL.ollama)
    }
  }, [state])

  const pickKind = (k: ProviderKind) => {
    // Swap prefilled defaults, but keep anything the user typed.
    if (!name.trim() || name === DEFAULT_NAME[kind]) setName(DEFAULT_NAME[k])
    if (!baseUrl.trim() || baseUrl === DEFAULT_BASE_URL[kind]) setBaseUrl(DEFAULT_BASE_URL[k])
    setKind(k)
  }

  const needsKey = kind === 'openai' || kind === 'gemini'
  const canSubmit =
    name.trim() &&
    ((kind !== 'openai_compatible' && kind !== 'ocr_server') || baseUrl.trim()) &&
    (!needsKey || editing !== null || apiKey.trim())

  const submit = async () => {
    if (!canSubmit || busy) return
    setBusy(true)
    try {
      if (editing) {
        const body: Record<string, string> = { name: name.trim(), base_url: baseUrl.trim() }
        if (apiKey.trim()) body.api_key = apiKey.trim()
        await api.patch<Provider>(`/api/providers/${editing.id}`, body)
        toast.success(t.models.providerSaved)
      } else {
        await api.post<Provider>('/api/providers', {
          name: name.trim(),
          kind,
          ...(baseUrl.trim() ? { base_url: baseUrl.trim() } : {}),
          ...(kind !== 'ollama' && apiKey.trim() ? { api_key: apiKey.trim() } : {}),
        })
        toast.success(t.models.providerAdded)
      }
      onSaved()
      onClose()
    } catch (err) {
      toast.error(t.common.somethingWrong, errorMessage(err))
      setBusy(false)
    }
  }

  return (
    <Modal
      open={state !== null}
      onClose={onClose}
      locked={busy}
      size="lg"
      title={editing ? t.models.editProvider : t.models.addProvider}
      onSubmit={submit}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            {t.common.cancel}
          </Button>
          <Button type="submit" loading={busy} disabled={!canSubmit}>
            {editing ? t.common.save : t.common.create}
          </Button>
        </>
      }
    >
      <div>
        <div className="mb-1.5 text-[12.5px] font-medium text-fg-2">{t.models.providerKind}</div>
        <div role="radiogroup" className="grid gap-2 sm:grid-cols-2">
          {KINDS.map((k) => {
            const active = kind === k
            const disabled = editing !== null && !active
            return (
              <button
                key={k}
                type="button"
                role="radio"
                aria-checked={active}
                disabled={disabled}
                onClick={() => pickKind(k)}
                className={cn(
                  'flex items-start gap-3 rounded-[10px] border p-3 text-start transition-colors outline-none focus-visible:ring-[3px] focus-visible:ring-(--wb-ring)',
                  active
                    ? 'border-brand-500 bg-accent-soft ring-1 ring-brand-500 ring-inset'
                    : 'border-line hover:border-line-strong hover:bg-surface-2',
                  disabled && 'cursor-not-allowed opacity-45',
                )}
              >
                <KindIcon kind={k} />
                <span className="min-w-0">
                  <span className="block text-[13.5px] font-medium text-fg">{t.models.kinds[k]}</span>
                  <span className="block text-[12px] leading-snug text-muted">{t.models.kindDesc[k]}</span>
                </span>
              </button>
            )
          })}
        </div>
      </div>

      <Field label={t.common.name}>
        {(id) => <Input id={id} value={name} maxLength={80} onChange={(e) => setName(e.target.value)} />}
      </Field>

      <Field label={t.models.baseUrl}>
        {(id) => (
          <Input
            id={id}
            value={baseUrl}
            onChange={(e) => setBaseUrl(e.target.value)}
            placeholder={
              DEFAULT_BASE_URL[kind] ||
              (kind === 'ocr_server' ? 'http://my-ocr-server:9000' : 'https://my-llm-server.example.com/v1')
            }
            className="wb-code font-mono text-[13px]"
            spellCheck={false}
          />
        )}
      </Field>

      {kind !== 'ollama' && (
        <Field
          label={t.models.apiKey}
          optional={kind === 'openai_compatible' || kind === 'ocr_server' ? t.common.optional : undefined}
          hint={editing ? t.models.apiKeyKeep : undefined}
        >
          {(id) => (
            <Input
              id={id}
              type="password"
              autoComplete="off"
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder={editing?.has_api_key ? '••••••••••••' : undefined}
              className="wb-code font-mono text-[13px]"
            />
          )}
        </Field>
      )}
    </Modal>
  )
}

function guessType(name: string): ModelType {
  if (/rerank|cross-encoder/i.test(name)) return 'rerank'
  return /embed|bge|e5-|gte-|minilm|nomic/i.test(name) ? 'embedding' : 'chat'
}

function AddModelModal({
  provider,
  onClose,
  onAdded,
}: {
  provider: Provider | null
  onClose: () => void
  onAdded: () => void
}) {
  const { t } = useI18n()
  const toast = useToast()
  const remote = useApi<{ name: string }[]>(provider ? `/api/providers/${provider.id}/remote-models` : null)
  const [name, setName] = useState('')
  const [label, setLabel] = useState('')
  const [type, setType] = useState<ModelType>('chat')
  const [typeTouched, setTypeTouched] = useState(false)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (provider) {
      setName('')
      setLabel('')
      // An OCR server only has reading models.
      setType(provider.kind === 'ocr_server' ? 'ocr' : 'chat')
      setTypeTouched(provider.kind === 'ocr_server')
      setBusy(false)
    }
  }, [provider])

  const onName = (v: string) => {
    setName(v)
    if (!typeTouched) setType(guessType(v))
  }

  const options = useMemo(
    () => [...new Set((remote.data ?? []).map((m) => m.name))].sort((a, b) => a.localeCompare(b)),
    [remote.data],
  )

  const submit = async () => {
    if (!provider || !name.trim() || busy) return
    setBusy(true)
    try {
      await api.post<Model>('/api/models', {
        provider_id: provider.id,
        name: name.trim(),
        ...(label.trim() ? { label: label.trim() } : {}),
        type,
      })
      toast.success(t.models.modelAdded)
      onAdded()
      onClose()
    } catch (err) {
      toast.error(t.common.somethingWrong, errorMessage(err))
      setBusy(false)
    }
  }

  return (
    <Modal
      open={provider !== null}
      onClose={onClose}
      locked={busy}
      title={provider ? fmt(t.models.addModelTitle, { provider: provider.name }) : ''}
      onSubmit={submit}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            {t.common.cancel}
          </Button>
          <Button type="submit" loading={busy} disabled={!name.trim()}>
            {t.models.addModel}
          </Button>
        </>
      }
    >
      <Field
        label={t.models.modelName}
        hint={remote.error ? undefined : t.models.modelNameHint}
        error={remote.error ? t.models.remoteFailed : null}
      >
        {(id) => (
          <Combobox
            id={id}
            value={name}
            onChange={onName}
            options={options}
            loading={remote.loading}
            placeholder={t.models.modelSearch}
            emptyText={remote.loading ? t.models.loadingRemote : t.common.noResults}
            customLabel={(v) => fmt(t.models.useCustom, { name: v })}
          />
        )}
      </Field>

      <Field label={t.models.label} optional={t.common.optional}>
        {(id) => (
          <Input
            id={id}
            value={label}
            maxLength={80}
            onChange={(e) => setLabel(e.target.value)}
            placeholder={name || t.models.labelPlaceholder}
          />
        )}
      </Field>

      {provider?.kind !== 'ocr_server' && (
      <div className="space-y-1.5">
        <div className="text-[12.5px] font-medium text-fg-2">{t.models.type}</div>
        <Segmented<ModelType>
          value={type}
          onChange={(v) => {
            setType(v)
            setTypeTouched(true)
          }}
          items={[
            { key: 'chat', label: t.models.types.chat, icon: <MessageSquare className="size-3.5" /> },
            { key: 'embedding', label: t.models.types.embedding, icon: <Layers className="size-3.5" /> },
            { key: 'rerank', label: t.models.types.rerank, icon: <ListOrdered className="size-3.5" /> },
          ]}
        />
      </div>
      )}
    </Modal>
  )
}

