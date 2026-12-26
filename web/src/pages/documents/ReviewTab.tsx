import { useEffect, useState } from 'react'
import { UserCheck } from 'lucide-react'
import { useI18n } from '../../i18n'
import { useApi } from '../../lib/useApi'
import { api } from '../../lib/api'
import type { DocProject, DocRun, DocRunDetail, DocType } from '../../lib/documents'
import { cn, errorMessage, formatDateTime } from '../../lib/utils'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { EmptyState, ErrorState } from '../../components/ui/EmptyState'
import { Field, Select } from '../../components/ui/Field'
import { PageLoader } from '../../components/ui/Spinner'
import { useToast } from '../../components/ui/Toast'
import { RunView } from './RunView'
import { base, useReason } from './shared'

/** Documents whose type was uncertain. A person confirms the type (then extraction continues) or rejects them. */
export function ReviewTab({ project, onChanged }: { project: DocProject; onChanged: () => void }) {
  const { t, locale } = useI18n()
  const toast = useToast()
  const reason = useReason()
  const runs = useApi<DocRun[]>(`${base(project)}/runs?status=needs_review&limit=200`)
  const types = useApi<DocType[]>(`${base(project)}/types`)
  const [selected, setSelected] = useState<string | null>(null)
  // Split files hold several documents; they are shown for information but have no single type to confirm.
  const list = (runs.data ?? []).filter((r) => r.split === 'none')
  const current = list.find((r) => r.id === selected) ?? list[0]
  const detail = useApi<DocRunDetail>(current ? `${base(project)}/runs/${current.id}` : null)
  const [type, setType] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => setType(current?.detected_type ?? ''), [current?.id, current?.detected_type])

  if (runs.loading && !runs.data) return <PageLoader />
  if (runs.error) return <ErrorState message={runs.error} onRetry={runs.reload} retryLabel={t.common.retry} />
  if (!current) {
    return <EmptyState icon={<UserCheck />} title={t.documents.review.empty} description={t.documents.review.emptyDesc} />
  }

  const decide = async (docType: string | null) => {
    setBusy(true)
    try {
      await api.post(`${base(project)}/runs/${current.id}/review`, { doc_type: docType })
      toast.success(docType ? t.documents.review.accepted : t.documents.review.rejected)
      setSelected(null)
      await runs.reload()
      onChanged()
    } catch (err) {
      toast.error(t.common.somethingWrong, errorMessage(err))
    } finally {
      setBusy(false)
    }
  }
  const known = (types.data ?? []).some((x) => x.name === type)

  return (
    <div className="grid gap-4 lg:grid-cols-[220px_minmax(0,1fr)]">
      <ul className="space-y-1.5 lg:max-h-[80vh] lg:overflow-auto">
        {list.map((r) => (
          <li key={r.id}>
            <button
              type="button"
              aria-pressed={r.id === current.id}
              onClick={() => setSelected(r.id)}
              className={cn(
                'block w-full rounded-[8px] border px-3 py-2 text-start outline-none focus-visible:ring-[3px] focus-visible:ring-(--wb-ring)',
                r.id === current.id ? 'border-brand-500 bg-accent-soft' : 'border-line hover:bg-surface-2',
              )}
            >
              <span className="block truncate text-[13px] font-medium text-fg" dir="auto">
                {r.filename}
              </span>
              <span className="block text-[12px] text-muted">{reason(r.reason)}</span>
              <span className="block text-[11.5px] text-subtle">
                {formatDateTime(r.created_at, locale)} · {t.documents.test.source[r.source]}
              </span>
            </button>
          </li>
        ))}
      </ul>
      <div className="min-w-0 space-y-4">
        <Card className="flex flex-wrap items-end gap-3 p-4">
          <Field label={t.documents.review.decide} className="min-w-56 flex-1">
            {(id) => (
              <Select id={id} value={known ? type : ''} onChange={(e) => setType(e.target.value)}>
                <option value="" disabled>
                  {t.documents.review.choose}
                </option>
                {(types.data ?? []).map((x) => (
                  <option key={x.id} value={x.name}>
                    {x.name}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          <Button disabled={!known} loading={busy} onClick={() => void decide(type)}>
            {t.documents.review.accept}
          </Button>
          <Button variant="danger-soft" disabled={busy} onClick={() => void decide(null)}>
            {t.documents.review.reject}
          </Button>
        </Card>
        {detail.data?.id === current.id ? <RunView run={detail.data} narrow /> : <PageLoader />}
      </div>
    </div>
  )
}
