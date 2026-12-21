import { Fragment, useMemo, useState } from 'react'
import { ChevronDown, ChevronLeft, ChevronRight, RefreshCw, ScrollText, Search, Server } from 'lucide-react'
import { useI18n } from '../i18n'
import { useAuth } from '../context/auth'
import { useApi } from '../lib/useApi'
import type { AuditEvent } from '../lib/types'
import { cn, fmt } from '../lib/utils'
import { Avatar, PageHeader } from '../components/ui/PageHeader'
import { Card } from '../components/ui/Card'
import { Button } from '../components/ui/Button'
import { Input, Select } from '../components/ui/Field'
import { Skeleton } from '../components/ui/Spinner'
import { EmptyState, ErrorState } from '../components/ui/EmptyState'
import { NotFoundPage } from './NotFoundPage'

const PAGE_SIZE = 50

/** Actions the API records (`AuditService.record` call sites). The filter is an exact match. */
const ACTIONS = [
  'auth.login',
  'auth.login_failed',
  'auth.refresh_reuse_detected',
  'setup.completed',
  'user.created',
  'user.updated',
  'user.deleted',
  'user.password_changed',
  'provider.created',
  'provider.updated',
  'provider.deleted',
  'provider.bootstrapped',
  'model.added',
  'model.removed',
  'model.pull_started',
  'model.deleted_from_server',
  'knowledge.created',
  'knowledge.deleted',
  'knowledge.documents_uploaded',
  'knowledge.document_deleted',
  'knowledge.ingest_document',
  'agent.created',
  'agent.deleted',
  'api_key.created',
  'api_key.revoked',
]

type Tone = 'danger' | 'warning' | 'success' | 'neutral'

function actionTone(action: string): Tone {
  if (action === 'auth.login_failed' || action === 'auth.refresh_reuse_detected') return 'danger'
  if (action.endsWith('deleted') || action.endsWith('removed') || action.endsWith('revoked')) return 'warning'
  if (action.endsWith('created') || action.endsWith('added')) return 'success'
  return 'neutral'
}

const toneDot: Record<Tone, string> = {
  danger: 'bg-red-500',
  warning: 'bg-amber-500',
  success: 'bg-emerald-500',
  neutral: 'bg-subtle',
}

function formatTimestamp(iso: string, locale: string) {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return '—'
  return d.toLocaleString(locale, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  })
}

function stringify(v: unknown) {
  return typeof v === 'string' ? v : JSON.stringify(v)
}

function ActionChip({ action }: { action: string }) {
  return (
    <span
      className="inline-flex h-[22px] max-w-full items-center gap-1.5 rounded-[6px] bg-surface-2 px-1.5 font-mono text-[12px] text-fg-2 ring-1 ring-line ring-inset"
      dir="ltr"
    >
      <span className={cn('size-1.5 shrink-0 rounded-full', toneDot[actionTone(action)])} aria-hidden="true" />
      <span className="truncate">{action}</span>
    </span>
  )
}

function Actor({ label, fallback }: { label: string; fallback: string }) {
  if (!label) {
    return (
      <span className="flex min-w-0 items-center gap-2 text-muted">
        <span className="inline-flex size-5 shrink-0 items-center justify-center rounded-full bg-surface-3 text-muted">
          <Server className="size-3" />
        </span>
        <span className="truncate">{fallback}</span>
      </span>
    )
  }
  return (
    <span className="flex min-w-0 items-center gap-2">
      <Avatar name={label} className="size-5 text-[9px]" />
      <span className="truncate text-fg" title={label} dir="auto">
        {label}
      </span>
    </span>
  )
}

export function AuditPage() {
  const { can } = useAuth()
  if (!can('audit:view')) return <NotFoundPage />
  return <AuditLog />
}

function AuditLog() {
  const { t, locale } = useI18n()
  const [page, setPage] = useState(0)
  const [action, setAction] = useState('')
  const [query, setQuery] = useState('')
  const [expanded, setExpanded] = useState<Set<string>>(() => new Set())

  const params = new URLSearchParams({ limit: String(PAGE_SIZE), offset: String(page * PAGE_SIZE) })
  if (action) params.set('action', action)
  const events = useApi<AuditEvent[]>(`/api/audit?${params.toString()}`)

  const data = events.data
  const rows = data ?? []
  const hasNext = rows.length === PAGE_SIZE

  const visible = useMemo(() => {
    const list = data ?? []
    const q = query.trim().toLowerCase()
    if (!q) return list
    return list.filter((ev) =>
      [ev.actor_label, ev.action, ev.target_type, ev.target_id, ev.ip_address, JSON.stringify(ev.details ?? {})]
        .filter(Boolean)
        .some((v) => String(v).toLowerCase().includes(q)),
    )
  }, [data, query])

  const toggle = (id: string) =>
    setExpanded((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })

  const from = page * PAGE_SIZE + 1
  const to = page * PAGE_SIZE + rows.length

  return (
    <div>
      <PageHeader
        title={t.audit.title}
        description={t.audit.subtitle}
        actions={
          <Button
            variant="secondary"
            icon={<RefreshCw className={cn(events.loading && 'animate-spin')} />}
            onClick={() => void events.reload()}
          >
            {t.audit.refresh}
          </Button>
        }
      />

      <Card className="overflow-hidden">
        {/* Toolbar */}
        <div className="flex flex-wrap items-center gap-2 border-b border-line px-3 py-2.5">
          <label htmlFor="audit-action" className="sr-only">
            {t.audit.filter}
          </label>
          <div className="w-full sm:w-60">
            <Select
              id="audit-action"
              value={action}
              onChange={(e) => {
                setAction(e.target.value)
                setPage(0)
              }}
              className="font-mono text-[12.5px]"
            >
              <option value="">{t.audit.allActions}</option>
              {ACTIONS.map((a) => (
                <option key={a} value={a}>
                  {a}
                </option>
              ))}
            </Select>
          </div>
          <div className="relative w-full sm:w-60">
            <Search className="pointer-events-none absolute start-2.5 top-1/2 size-3.5 -translate-y-1/2 text-subtle" />
            <Input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={t.audit.filterPlaceholder}
              aria-label={t.audit.filterPlaceholder}
              className="ps-8"
            />
          </div>
        </div>

        {events.loading && !events.data ? (
          <div className="divide-y divide-line">
            {Array.from({ length: 6 }, (_, i) => (
              <div key={i} className="flex h-12 items-center gap-6 px-3.5">
                <Skeleton className="h-3 w-32" />
                <Skeleton className="h-3 w-28" />
                <Skeleton className="h-5 w-24 rounded-[6px]" />
                <Skeleton className="h-3 w-20 max-md:hidden" />
              </div>
            ))}
          </div>
        ) : events.error ? (
          <div className="p-4">
            <ErrorState message={events.error} onRetry={events.reload} retryLabel={t.common.retry} />
          </div>
        ) : rows.length === 0 ? (
          <EmptyState compact className="py-14" icon={<ScrollText />} title={t.audit.empty} description={t.audit.emptyDesc} />
        ) : (
          <div className="overflow-x-auto">
            <table className="wb-table">
              <thead>
                <tr>
                  <th>{t.audit.time}</th>
                  <th>{t.audit.actor}</th>
                  <th>{t.audit.action}</th>
                  <th>{t.audit.target}</th>
                  <th className="max-lg:hidden">{t.audit.ip}</th>
                  <th className="max-xl:hidden">{t.audit.details}</th>
                  <th className="w-px">
                    <span className="sr-only">{t.audit.details}</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {visible.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="text-center text-[13px] text-muted">
                      {t.audit.noMatches}
                    </td>
                  </tr>
                ) : (
                  visible.map((ev) => {
                    const details = Object.entries(ev.details ?? {})
                    const hasDetails = details.length > 0
                    const open = expanded.has(ev.id)
                    const summary = details.map(([k, v]) => `${k}: ${stringify(v)}`).join(' · ')
                    return (
                      <Fragment key={ev.id}>
                        <tr
                          className={cn(hasDetails && 'cursor-pointer', open && 'bg-surface-2/60')}
                          onClick={hasDetails ? () => toggle(ev.id) : undefined}
                        >
                          <td
                            className="text-[13px] whitespace-nowrap text-muted tabular-nums"
                            title={ev.created_at}
                          >
                            {formatTimestamp(ev.created_at, locale)}
                          </td>
                          <td className="max-w-56">
                            <Actor label={ev.actor_label} fallback={t.audit.system} />
                          </td>
                          <td className="whitespace-nowrap">
                            <ActionChip action={ev.action} />
                          </td>
                          <td className="whitespace-nowrap text-[13px] text-fg-2">
                            {ev.target_type ? (
                              <span title={ev.target_id ?? undefined}>
                                {ev.target_type}
                                {ev.target_id && (
                                  <code className="wb-code ms-1.5 font-mono text-[12px] text-subtle" dir="ltr">
                                    {ev.target_id.slice(0, 8)}
                                  </code>
                                )}
                              </span>
                            ) : (
                              <span className="text-subtle">—</span>
                            )}
                          </td>
                          <td className="whitespace-nowrap max-lg:hidden">
                            <span className="font-mono text-[12.5px] text-muted" dir="ltr">
                              {ev.ip_address ?? '—'}
                            </span>
                          </td>
                          <td className="max-w-72 text-[12.5px] text-muted max-xl:hidden">
                            {hasDetails ? (
                              <span className="block truncate" dir="auto" title={JSON.stringify(ev.details, null, 2)}>
                                {summary}
                              </span>
                            ) : (
                              <span className="text-subtle">—</span>
                            )}
                          </td>
                          <td className="whitespace-nowrap">
                            {hasDetails && (
                              <Button
                                variant="ghost"
                                size="icon-sm"
                                aria-expanded={open}
                                aria-label={open ? t.audit.hideDetails : t.audit.showDetails}
                                title={open ? t.audit.hideDetails : t.audit.showDetails}
                                onClick={(e) => {
                                  e.stopPropagation()
                                  toggle(ev.id)
                                }}
                              >
                                <ChevronDown className={cn('transition-transform', open && 'rotate-180')} />
                              </Button>
                            )}
                          </td>
                        </tr>
                        {open && (
                          <tr className="hover:bg-transparent!">
                            <td colSpan={7} className="h-auto! bg-surface-2/40 py-3">
                              <dl className="grid gap-x-6 gap-y-1.5 text-[12.5px] sm:grid-cols-[max-content_minmax(0,1fr)]">
                                {ev.ip_address && (
                                  <Fragment>
                                    <dt className="text-muted lg:hidden">{t.audit.ip}</dt>
                                    <dd className="font-mono text-fg-2 lg:hidden" dir="ltr">
                                      {ev.ip_address}
                                    </dd>
                                  </Fragment>
                                )}
                                {ev.target_id && (
                                  <Fragment>
                                    <dt className="text-muted">{t.audit.target}</dt>
                                    <dd className="font-mono break-all text-fg-2" dir="ltr">
                                      {ev.target_type ? `${ev.target_type} · ` : ''}
                                      {ev.target_id}
                                    </dd>
                                  </Fragment>
                                )}
                                {details.map(([k, v]) => (
                                  <Fragment key={k}>
                                    <dt className="font-mono text-muted" dir="ltr">
                                      {k}
                                    </dt>
                                    <dd className="font-mono break-all whitespace-pre-wrap text-fg-2" dir="auto">
                                      {stringify(v)}
                                    </dd>
                                  </Fragment>
                                ))}
                              </dl>
                            </td>
                          </tr>
                        )}
                      </Fragment>
                    )
                  })
                )}
              </tbody>
            </table>
          </div>
        )}

        {(rows.length > 0 || page > 0) && !events.error && (
          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line px-3.5 py-2">
            <span className="text-[12.5px] text-muted tabular-nums">
              {rows.length > 0 ? fmt(t.audit.range, { from, to }) : fmt(t.audit.page, { n: page + 1 })}
            </span>
            <div className="flex items-center gap-1">
              <Button
                variant="ghost"
                size="sm"
                icon={<ChevronLeft className="rtl:-scale-x-100" />}
                disabled={page === 0 || events.loading}
                onClick={() => setPage((p) => Math.max(0, p - 1))}
              >
                {t.common.previous}
              </Button>
              <Button variant="ghost" size="sm" disabled={!hasNext || events.loading} onClick={() => setPage((p) => p + 1)}>
                {t.common.next}
                <ChevronRight className="rtl:-scale-x-100" />
              </Button>
            </div>
          </div>
        )}
      </Card>
    </div>
  )
}
