import { useCallback, useEffect, useRef, useState } from 'react'
import { CircleAlert, CircleCheck, Download, ExternalLink, Layers, MessageSquare } from 'lucide-react'
import { useI18n } from '../../i18n'
import { streamSSE } from '../../lib/api'
import type { ModelType, Provider, PullEvent } from '../../lib/types'
import { cn, errorMessage, fmt, formatBytes } from '../../lib/utils'
import { Modal } from '../ui/Modal'
import { Button } from '../ui/Button'
import { Field, Input } from '../ui/Field'
import { Segmented } from '../ui/Tabs'
import { useToast } from '../ui/Toast'

export type PullState = {
  name: string
  phase: 'running' | 'done' | 'error' | 'cancelled'
  status: string
  completed: number | null
  total: number | null
  error?: string
}

const SUGGESTIONS = [
  'qwen2.5:1.5b',
  'qwen2.5:7b',
  'qwen3:4b',
  'llama3.2:3b',
  'gemma3:4b',
  'qwen3-embedding:0.6b',
  'nomic-embed-text',
]

export function pullPercent(p: PullState): number | null {
  if (p.completed == null || p.total == null || p.total <= 0) return null
  return Math.max(0, Math.min(100, (p.completed / p.total) * 100))
}

/**
 * Tracks one model download per provider. Streams keep running when the modal
 * is closed; `onFinished` fires once a pull completes successfully.
 */
export function usePulls(onFinished: () => void) {
  const { t } = useI18n()
  const toast = useToast()
  const [pulls, setPulls] = useState<Record<string, PullState>>({})
  const controllers = useRef<Record<string, AbortController>>({})
  const onFinishedRef = useRef(onFinished)
  onFinishedRef.current = onFinished

  const update = (providerId: string, patch: Partial<PullState>) =>
    setPulls((all) => {
      const current = all[providerId]
      return current ? { ...all, [providerId]: { ...current, ...patch } } : all
    })

  const start = useCallback(
    async (provider: Provider, body: { name: string; type: ModelType; label?: string }) => {
      controllers.current[provider.id]?.abort()
      const ctrl = new AbortController()
      controllers.current[provider.id] = ctrl
      setPulls((all) => ({
        ...all,
        [provider.id]: { name: body.name, phase: 'running', status: '', completed: null, total: null },
      }))

      let finished = false
      try {
        await streamSSE<PullEvent>(
          `/api/providers/${provider.id}/pull`,
          body,
          (ev) => {
            if (ev.type === 'progress') {
              update(provider.id, { status: ev.status ?? '', completed: ev.completed, total: ev.total })
            } else if (ev.type === 'done') {
              finished = true
              update(provider.id, { phase: 'done', completed: null, total: null })
              toast.success(fmt(t.models.pull.done, { name: body.name }), t.models.pull.doneDesc)
              onFinishedRef.current()
            } else if (ev.type === 'error') {
              finished = true
              update(provider.id, { phase: 'error', error: ev.message })
              toast.error(t.models.pull.failed, ev.message)
            }
          },
          ctrl.signal,
        )
        if (!finished) {
          // Stream closed without a terminal event — treat as done and refresh.
          update(provider.id, { phase: 'done' })
          onFinishedRef.current()
        }
      } catch (err) {
        if (ctrl.signal.aborted) {
          update(provider.id, { phase: 'cancelled' })
          toast.info(t.models.pull.cancelled)
        } else {
          update(provider.id, { phase: 'error', error: errorMessage(err) })
          toast.error(t.models.pull.failed, errorMessage(err))
        }
      } finally {
        if (controllers.current[provider.id] === ctrl) delete controllers.current[provider.id]
      }
    },
    [t, toast],
  )

  const cancel = useCallback((providerId: string) => controllers.current[providerId]?.abort(), [])

  const clear = useCallback((providerId: string) => {
    setPulls((all) => {
      const next = { ...all }
      delete next[providerId]
      return next
    })
  }, [])

  return { pulls, start, cancel, clear }
}

export function PullProgress({ pull, compact }: { pull: PullState; compact?: boolean }) {
  const { t } = useI18n()
  const percent = pullPercent(pull)
  return (
    <div className={cn('w-full', compact ? 'space-y-1.5' : 'space-y-2')}>
      <div
        className="h-1 w-full overflow-hidden rounded-full bg-surface-3"
        role="progressbar"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={percent === null ? undefined : Math.round(percent)}
        aria-label={pull.name}
      >
        {percent === null ? (
          <div className="h-full w-1/3 animate-pulse rounded-full bg-brand-500" />
        ) : (
          <div
            className="h-full rounded-full bg-brand-500 transition-[width] duration-300 ease-out"
            style={{ width: `${percent}%` }}
          />
        )}
      </div>
      <div className="flex items-center justify-between gap-3 font-mono text-[11.5px]">
        <span className="min-w-0 truncate text-muted" dir="auto">
          {pull.status || t.models.pull.preparing}
        </span>
        <span className="shrink-0 text-fg-2 tabular-nums" dir="ltr">
          {percent !== null && `${percent.toFixed(0)}%`}
          {pull.completed != null && pull.total != null && pull.total > 0 && !compact && (
            <span className="ms-2 text-muted">
              {formatBytes(pull.completed)} / {formatBytes(pull.total)}
            </span>
          )}
        </span>
      </div>
    </div>
  )
}

export function PullModelModal({
  provider,
  pull,
  onClose,
  onStart,
  onCancel,
  onReset,
}: {
  provider: Provider | null
  pull: PullState | undefined
  onClose: () => void
  onStart: (provider: Provider, body: { name: string; type: ModelType; label?: string }) => void
  onCancel: (providerId: string) => void
  onReset: (providerId: string) => void
}) {
  const { t } = useI18n()
  const [name, setName] = useState('')
  const [type, setType] = useState<ModelType>('chat')
  const [typeTouched, setTypeTouched] = useState(false)
  const [label, setLabel] = useState('')

  useEffect(() => {
    if (provider && (!pull || pull.phase !== 'running')) {
      setName('')
      setType('chat')
      setTypeTouched(false)
      setLabel('')
    }
    // Only reset when the modal opens for a provider.
  }, [provider])

  const onName = (v: string) => {
    setName(v)
    if (!typeTouched) setType(/embed/i.test(v) ? 'embedding' : 'chat')
  }

  const submit = () => {
    if (!provider || !name.trim()) return
    onStart(provider, { name: name.trim(), type, ...(label.trim() ? { label: label.trim() } : {}) })
  }

  const showProgress = pull && pull.phase !== 'cancelled'
  const running = pull?.phase === 'running'

  let footer
  if (showProgress && running) {
    footer = (
      <>
        <Button variant="danger-soft" onClick={() => provider && onCancel(provider.id)}>
          {t.models.pull.cancel}
        </Button>
        <Button variant="secondary" onClick={onClose}>
          {t.models.pull.background}
        </Button>
      </>
    )
  } else if (showProgress && pull.phase === 'error') {
    footer = (
      <>
        <Button variant="secondary" onClick={onClose}>
          {t.common.close}
        </Button>
        <Button onClick={() => provider && onReset(provider.id)}>{t.models.pull.again}</Button>
      </>
    )
  } else if (showProgress) {
    footer = <Button onClick={onClose}>{t.common.close}</Button>
  } else {
    footer = (
      <>
        <Button variant="secondary" onClick={onClose}>
          {t.common.cancel}
        </Button>
        <Button type="submit" disabled={!name.trim()} icon={<Download className="size-4" />}>
          {t.models.pull.start}
        </Button>
      </>
    )
  }

  return (
    <Modal
      open={provider !== null}
      onClose={onClose}
      title={provider ? fmt(t.models.pull.title, { provider: provider.name }) : ''}
      description={showProgress ? undefined : t.models.pull.desc}
      onSubmit={showProgress ? undefined : submit}
      footer={footer}
    >
      {showProgress ? (
        <div className="space-y-4 py-1">
          <div className="flex items-start gap-2.5">
            <span
              className={cn(
                'mt-0.5 shrink-0 [&_svg]:size-4',
                pull.phase === 'done'
                  ? 'text-emerald-600 dark:text-emerald-400'
                  : pull.phase === 'error'
                    ? 'text-red-600 dark:text-red-400'
                    : 'text-muted',
              )}
            >
              {pull.phase === 'done' ? (
                <CircleCheck />
              ) : pull.phase === 'error' ? (
                <CircleAlert />
              ) : (
                <Download className="animate-pulse" />
              )}
            </span>
            <div className="min-w-0">
              <p className="truncate text-[13.5px] font-medium text-fg">
                {pull.phase === 'done'
                  ? fmt(t.models.pull.done, { name: pull.name })
                  : pull.phase === 'error'
                    ? t.models.pull.failed
                    : fmt(t.models.pull.downloading, { name: pull.name })}
              </p>
              <p className="mt-0.5 truncate font-mono text-[12px] text-muted">
                <bdi dir="ltr">{pull.name}</bdi>
              </p>
            </div>
          </div>
          {running && <PullProgress pull={pull} />}
          {pull.phase === 'done' && <p className="text-[13px] text-muted">{t.models.pull.doneDesc}</p>}
          {pull.phase === 'error' && (
            <div
              className="rounded-[8px] border border-red-600/20 bg-red-500/5 px-3 py-2.5 font-mono text-[12px] break-words text-red-700 dark:border-red-400/25 dark:text-red-300"
              dir="auto"
            >
              {pull.error}
            </div>
          )}
        </div>
      ) : (
        <>
          <Field label={t.models.modelName}>
            {(id) => (
              <Input
                id={id}
                value={name}
                onChange={(e) => onName(e.target.value)}
                placeholder={t.models.pull.namePlaceholder}
                className="wb-code font-mono text-[13px]"
                spellCheck={false}
                autoComplete="off"
              />
            )}
          </Field>

          <div>
            <div className="mb-1.5 text-[12.5px] font-medium text-fg-2">{t.models.pull.suggestions}</div>
            <div className="flex flex-wrap gap-1.5">
              {SUGGESTIONS.map((s) => (
                <button
                  key={s}
                  type="button"
                  dir="ltr"
                  onClick={() => onName(s)}
                  aria-pressed={name === s}
                  className={cn(
                    'inline-flex h-7 items-center rounded-[6px] border px-2 font-mono text-[12px] transition-colors outline-none focus-visible:ring-[3px] focus-visible:ring-(--wb-ring)',
                    name === s
                      ? 'border-brand-500/50 bg-accent-soft text-accent-fg'
                      : 'border-line bg-surface text-fg-2 hover:border-line-strong hover:bg-surface-2',
                  )}
                >
                  {s}
                </button>
              ))}
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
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
                ]}
              />
            </div>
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
          </div>

          <p className="rounded-[8px] border border-line bg-surface-2/50 px-3 py-2.5 text-[12.5px] leading-relaxed text-muted">
            {t.models.pull.hint}{' '}
            <a
              href="https://ollama.com/library"
              target="_blank"
              rel="noreferrer noopener"
              dir="ltr"
              className="inline-flex items-center gap-1 align-baseline font-medium text-accent-fg hover:underline"
            >
              {t.models.pull.library}
              <ExternalLink className="size-3" />
            </a>
          </p>
        </>
      )}
    </Modal>
  )
}
