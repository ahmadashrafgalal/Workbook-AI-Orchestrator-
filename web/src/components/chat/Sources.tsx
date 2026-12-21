import { useState } from 'react'
import { ChevronDown, FileText } from 'lucide-react'
import { useI18n } from '../../i18n'
import type { Citation } from '../../lib/types'
import { cn, fmt } from '../../lib/utils'

/** Collapsible list of citation chips; clicking a chip reveals its snippet. */
export function Sources({ citations }: { citations: Citation[] }) {
  const { t } = useI18n()
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState<number | null>(null)

  if (citations.length === 0) return null
  const current = active !== null ? citations[active] : undefined

  return (
    <div className="mt-3">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="inline-flex items-center gap-1.5 rounded-md px-1.5 py-1 -ms-1.5 text-[12.5px] font-medium text-muted transition-colors hover:bg-surface-2 hover:text-fg"
      >
        <ChevronDown className={cn('size-3.5 transition-transform', !open && 'ltr:-rotate-90 rtl:rotate-90')} />
        {fmt(t.playground.sourcesCount, { n: citations.length })}
      </button>

      {open && (
        <div className="mt-1.5 animate-fade-in">
          <div className="flex flex-wrap gap-1.5">
            {citations.map((c, i) => (
              <button
                key={`${c.document_id}-${c.chunk_index}-${i}`}
                type="button"
                onClick={() => setActive(active === i ? null : i)}
                aria-pressed={active === i}
                title={c.section ? `${c.filename} — ${c.section}` : c.filename}
                className={cn(
                  'inline-flex h-6 max-w-[260px] items-center gap-1.5 rounded-[6px] border ps-1 pe-2 text-[12px] transition-colors',
                  active === i
                    ? 'border-brand-500/40 bg-accent-soft text-accent-fg'
                    : 'border-line bg-surface text-fg-2 hover:border-line-strong hover:bg-surface-2',
                )}
              >
                <span className="flex size-4 shrink-0 items-center justify-center rounded-[4px] bg-surface-3 text-[10px] font-semibold text-fg-2 tabular-nums">
                  {i + 1}
                </span>
                <FileText className="size-3.5 shrink-0 opacity-70" />
                <span className="truncate">{c.filename}</span>
              </button>
            ))}
          </div>

          {current && (
            <div className="mt-2 animate-fade-in rounded-[8px] border border-line bg-surface-2/50 p-3">
              <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2 text-[12px] text-muted">
                <span className="min-w-0 truncate font-medium text-fg-2" dir="auto" title={current.section ?? undefined}>
                  {current.filename} ·{' '}
                  {current.section ? current.section.split(' › ').slice(-1)[0] : fmt(t.playground.chunk, { n: current.chunk_index + 1 })}
                </span>
                <span className="font-mono tabular-nums">{fmt(t.playground.score, { score: current.score.toFixed(3) })}</span>
              </div>
              <p className="max-h-48 overflow-y-auto text-[13px] leading-relaxed whitespace-pre-wrap text-fg-2" dir="auto">
                {current.content}
              </p>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
