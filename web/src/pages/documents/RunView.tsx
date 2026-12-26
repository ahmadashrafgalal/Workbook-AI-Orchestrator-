import { useEffect, useState } from 'react'
import { TriangleAlert } from 'lucide-react'
import { useI18n } from '../../i18n'
import { boxOf, isOpen, typedValue, type DocRunDetail, type FieldValue } from '../../lib/documents'
import { cn, fmt } from '../../lib/utils'
import { CodeBlock } from '../../components/ui/CodeBlock'
import { Spinner } from '../../components/ui/Spinner'
import { Segmented } from '../../components/ui/Tabs'
import { CodeSamples } from './samples'
import { PageView, percent, RunBadge, useReason, useWarning, type Overlay } from './shared'

const COLORS = ['#0066ff', '#0f9d6b', '#c2410c', '#7c3aed', '#be123c', '#0e7490', '#a16207', '#4d7c0f']
type View = 'fields' | 'content' | 'result' | 'code'
type Row = { path: string; value: FieldValue; color: string }

function flatten(fields: Record<string, FieldValue>): Row[] {
  return Object.entries(fields).flatMap(([name, value], i) => {
    const color = COLORS[i % COLORS.length]!
    if (!value.valueArray) return [{ path: name, value, color }]
    return value.valueArray.flatMap((row, r) =>
      Object.entries(row.valueObject).map(([column, cell]) => ({ path: `${name}[${r + 1}].${column}`, value: cell, color })),
    )
  })
}

/** One analysed document: the page on one side, what was found on the other. */
export function RunView({ run, narrow }: { run: DocRunDetail; narrow?: boolean }) {
  const { t } = useI18n()
  const reason = useReason()
  const warning = useWarning()
  const [view, setView] = useState<View>('fields')
  const [page, setPage] = useState(1)
  const [active, setActive] = useState<string | null>(null)
  const result = run.response.analyzeResult
  const documents = result?.documents ?? []
  const rows = documents.flatMap((d) => flatten(d.fields ?? {}))
  const first = result?.pages[0]?.pageNumber ?? 1
  useEffect(() => {
    setPage(first)
    setActive(null)
  }, [run.id, first])

  const overlays: Overlay[] = rows.flatMap((r) =>
    (r.value.boundingRegions ?? [])
      .filter((b) => b.pageNumber === page)
      .map((b) => {
        const size = run.pages[b.pageNumber - 1]!
        return {
          key: r.path,
          ...boxOf(b.polygon.map((v, i) => v / (i % 2 ? size.height : size.width))),
          color: r.color,
          label: r.path,
          active: active === r.path,
        }
      }),
  )
  const show = (row: Row) => {
    setActive(row.path)
    const at = row.value.boundingRegions?.[0]?.pageNumber
    if (at) setPage(at)
  }
  const model = run.model.replace(/ v\d+$/, '')

  return (
    <div className={cn('grid gap-4', narrow ? 'xl:grid-cols-2' : 'lg:grid-cols-2')}>
      <PageView
        projectId={run.project_id}
        fileId={run.file_id}
        pageCount={run.pages.length}
        page={page}
        onPage={setPage}
        overlays={overlays}
        onSelect={setActive}
      />
      <div className="min-w-0 space-y-3">
        <div className="space-y-2 rounded-[10px] border border-line px-4 py-3">
          <div className="flex flex-wrap items-center gap-2">
            <RunBadge status={run.status} />
            {isOpen(run) && <Spinner className="size-3.5 text-brand-500" />}
            {documents.length === 1 && run.detected_type && (
              <span className="text-[13px] text-fg-2">
                {t.documents.test.detected}: <bdi className="font-mono text-[12.5px] font-medium text-fg">{run.detected_type}</bdi>
                {run.confidence !== null && <span className="ms-1.5 tabular-nums">({percent(run.confidence)})</span>}
              </span>
            )}
          </div>
          {run.expected_type && (
            <p className="text-[12.5px] text-muted">
              {t.documents.test.expected}: <bdi className="font-mono">{run.expected_type}</bdi>
            </p>
          )}
          {run.reason && <p className="text-[13px] text-fg-2">{reason(run.reason)}</p>}
          {run.error && <p className="text-[12.5px] text-red-600 dark:text-red-400">{run.error}</p>}
        </div>
        <Segmented<View>
          value={view}
          onChange={setView}
          items={(['fields', 'content', 'result', 'code'] as const).map((k) => ({ key: k, label: t.documents.test.views[k] }))}
        />
        {view === 'fields' && (
          <>
            {documents.length > 1 && (
              <ul className="divide-y divide-line rounded-[10px] border border-line text-[13px]">
                {documents.map((d, i) => (
                  <li key={i} className="flex flex-wrap items-center gap-x-3 gap-y-1 px-4 py-2">
                    <button
                      type="button"
                      className="font-mono text-[12.5px] font-medium text-accent-fg hover:underline"
                      onClick={() => setPage(d.boundingRegions[0]?.pageNumber ?? 1)}
                    >
                      {d.docType ?? '—'}
                    </button>
                    <span className="text-muted tabular-nums">
                      {t.documents.test.pages}: <bdi dir="ltr">{d.boundingRegions.map((r) => r.pageNumber).join(', ')}</bdi>
                    </span>
                    <span className="ms-auto tabular-nums">{percent(d.confidence)}</span>
                    {d.reason && <span className="w-full text-[12px] text-amber-700 dark:text-amber-400">{reason(d.reason)}</span>}
                  </li>
                ))}
              </ul>
            )}
            {rows.length > 0 ? (
              <ul className="divide-y divide-line overflow-hidden rounded-[10px] border border-line">
                {rows.map((r) => (
                  <li key={r.path}>
                    <button
                      type="button"
                      onClick={() => show(r)}
                      aria-pressed={active === r.path}
                      className={cn(
                        'flex w-full items-start gap-2.5 px-4 py-2.5 text-start outline-none hover:bg-surface-2 focus-visible:bg-surface-2',
                        active === r.path && 'bg-accent-soft',
                      )}
                    >
                      <span className="mt-1.5 size-2.5 shrink-0 rounded-[3px]" style={{ background: r.color }} />
                      <FieldText row={r} />
                    </button>
                  </li>
                ))}
              </ul>
            ) : (
              documents.length < 2 && !isOpen(run) && <p className="text-[13px] text-muted">{t.documents.test.noFields}</p>
            )}
            {result?.warnings?.map((w, i) => (
              <p key={i} className="flex items-start gap-2 text-[12.5px] text-amber-700 dark:text-amber-400">
                <TriangleAlert className="mt-0.5 size-3.5 shrink-0" />
                <span dir="auto">{warning(w)}</span>
              </p>
            ))}
          </>
        )}
        {view === 'content' && (
          <div
            dir="auto"
            className="max-h-[60vh] overflow-auto rounded-[10px] border border-line px-4 py-3 text-[13.5px] leading-7 whitespace-pre-wrap text-fg-2"
          >
            {result?.content || t.documents.test.noText}
          </div>
        )}
        {view === 'result' && <CodeBlock language="json" code={JSON.stringify(run.response, null, 2)} />}
        {view === 'code' && (
          <CodeSamples path={`/v1/documents/models/${model}:analyze`} expectedType={run.expected_type ?? undefined} />
        )}
      </div>
    </div>
  )
}

function FieldText({ row }: { row: Row }) {
  const { t } = useI18n()
  const { value } = row
  const typed = typedValue(value)
  const mark = value.valueSelectionMark ?? value.valueSignature
  const states = t.documents.fields.states as Record<string, string>
  const found = value.content !== undefined || mark !== undefined
  return (
    <span className="min-w-0 flex-1">
      <span className="flex items-baseline justify-between gap-3">
        <bdi dir="ltr" className="truncate font-mono text-[12px] text-muted">
          {row.path}
        </bdi>
        {found && !mark && (
          <span className="shrink-0 text-[12px] text-muted tabular-nums" title={t.documents.test.confidence}>
            {percent(value.confidence) ?? t.documents.test.unknown}
          </span>
        )}
      </span>
      <span className={cn('block text-[13.5px] break-words', found ? 'font-medium text-fg' : 'text-subtle')} dir="auto">
        {mark ? (states[mark] ?? mark) : (value.content ?? t.documents.test.notFound)}
      </span>
      {typed && !mark && (
        <span className="block text-[12px] text-muted">{fmt(t.documents.test.asValue, { value: typed })}</span>
      )}
    </span>
  )
}
