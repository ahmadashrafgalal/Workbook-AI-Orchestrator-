import { useEffect, useMemo, useState } from 'react'
import { FlaskConical, Trash2 } from 'lucide-react'
import { useI18n } from '../../i18n'
import { useApi } from '../../lib/useApi'
import { api } from '../../lib/api'
import { isOpen, type DocModel, type DocProject, type DocRunDetail, type DocType } from '../../lib/documents'
import { cn, errorMessage, fmt } from '../../lib/utils'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { EmptyState, ErrorState } from '../../components/ui/EmptyState'
import { Checkbox, Field, Input, Select } from '../../components/ui/Field'
import { PageLoader } from '../../components/ui/Spinner'
import { useToast } from '../../components/ui/Toast'
import { RunView } from './RunView'
import { DropZone, Note, RunBadge, usePolling } from './shared'

const SPLITS = ['none', 'auto', 'perPage'] as const

export function TestTab({ project, onTrain }: { project: DocProject; onTrain: () => void }) {
  const { t } = useI18n()
  const toast = useToast()
  const [showAll, setShowAll] = useState(false)
  const models = useApi<DocModel[]>(`/api/documents/models${showAll ? '' : `?project_id=${project.id}`}`)
  const [modelId, setModelId] = useState('')
  const [expected, setExpected] = useState('')
  const [pages, setPages] = useState('')
  const [split, setSplit] = useState<(typeof SPLITS)[number]>('none')
  const [workflow, setWorkflow] = useState(true)
  const [runs, setRuns] = useState<DocRunDetail[]>([])
  const [selected, setSelected] = useState<string | null>(null)
  const [busy, setBusy] = useState<string | null>(null)

  const ready = useMemo(() => (models.data ?? []).filter((m) => m.status === 'ready'), [models.data])
  // This project's model in use comes first, so testing never starts with another project's model by accident.
  const model =
    ready.find((m) => m.id === modelId) ??
    ready.find((m) => m.project_id === project.id && m.is_active) ??
    ready.find((m) => m.project_id === project.id) ??
    ready[0]
  const classifies = model?.kind === 'classification'
  const types = useApi<DocType[]>(model && classifies ? `/api/documents/projects/${model.project_id}/types` : null)
  useEffect(() => {
    setExpected('')
    setSplit('none')
  }, [model?.id])

  const refresh = async () => {
    const updated = await Promise.all(
      runs.filter(isOpen).map((r) =>
        api.get<DocRunDetail>(`/api/documents/projects/${r.project_id}/runs/${r.id}`).catch(() => r),
      ),
    )
    setRuns((list) => list.map((r) => updated.find((u) => u.id === r.id) ?? r))
  }
  usePolling(runs.some(isOpen), refresh, 2000)

  const start = async (files: File[]) => {
    if (!model) return
    for (const [i, file] of files.entries()) {
      setBusy(fmt(t.documents.upload.busy, { done: i, total: files.length }))
      const form = new FormData()
      form.append('file', file)
      if (pages.trim()) form.append('pages', pages.trim())
      if (classifies) {
        if (expected) form.append('expected_type', expected)
        form.append('split', split)
        form.append('workflow', String(workflow && split === 'none'))
      }
      try {
        const run = await api.upload<DocRunDetail>(`/api/documents/models/${model.id}/runs`, form)
        setRuns((list) => [run, ...list])
        setSelected(run.id)
      } catch (err) {
        toast.error(file.name, errorMessage(err))
      }
    }
    setBusy(null)
  }

  const remove = async (run: DocRunDetail) => {
    try {
      await api.del(`/api/documents/projects/${run.project_id}/runs/${run.id}`)
      setRuns((list) => list.filter((r) => r.id !== run.id))
    } catch (err) {
      toast.error(t.common.somethingWrong, errorMessage(err))
    }
  }

  if (models.loading && !models.data) return <PageLoader />
  if (models.error) return <ErrorState message={models.error} onRetry={models.reload} retryLabel={t.common.retry} />

  const allModels = (
    <label className="flex w-fit cursor-pointer items-center gap-2 text-[13px] text-fg-2">
      <Checkbox checked={showAll} onChange={setShowAll} />
      {t.documents.models.showAll}
    </label>
  )
  if (!model) {
    return (
      <div className="space-y-4">
        <EmptyState
          icon={<FlaskConical />}
          title={t.documents.test.noModels}
          description={t.documents.test.noModelsDesc}
          action={<Button onClick={onTrain}>{t.documents.tabs.models}</Button>}
        />
        {allModels}
      </div>
    )
  }

  const current = runs.find((r) => r.id === selected) ?? runs[0]
  return (
    <div className="space-y-4">
      <Card className="space-y-4 p-4">
        <div className="grid items-start gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Field label={t.documents.test.model} className="sm:col-span-2 lg:col-span-1">
            {(id) => (
              <Select id={id} value={model.id} onChange={(e) => setModelId(e.target.value)}>
                {ready.map((m) => (
                  <option key={m.id} value={m.id}>
                    {`${m.name} v${m.version}${m.is_active ? ` · ${t.documents.models.inUse}` : ''}${showAll ? ` — ${m.project_name}` : ''}`}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          {classifies && (
            <>
              <Field label={t.documents.test.expected} error={types.error ?? undefined}>
                {(id) => (
                  <Select id={id} value={expected} disabled={split !== 'none'} onChange={(e) => setExpected(e.target.value)}>
                    <option value="">{t.documents.test.expectedAny}</option>
                    {(types.data ?? []).map((x) => (
                      <option key={x.id} value={x.name}>
                        {x.name}
                      </option>
                    ))}
                  </Select>
                )}
              </Field>
              <Field label={t.documents.test.split}>
                {(id) => (
                  <Select
                    id={id}
                    value={split}
                    onChange={(e) => {
                      setSplit(e.target.value as (typeof SPLITS)[number])
                      setExpected('')
                    }}
                  >
                    {SPLITS.map((s) => (
                      <option key={s} value={s}>
                        {t.documents.test.splits[s]}
                      </option>
                    ))}
                  </Select>
                )}
              </Field>
            </>
          )}
          <Field label={t.documents.test.pages}>
            {(id) => (
              <Input
                id={id}
                dir="ltr"
                value={pages}
                onChange={(e) => setPages(e.target.value)}
                placeholder={t.documents.test.pagesPlaceholder}
              />
            )}
          </Field>
        </div>
        <div className="flex flex-wrap gap-x-6 gap-y-2">
          {allModels}
          {classifies && (
            <label className="flex cursor-pointer items-center gap-2 text-[13px] text-fg-2">
              <Checkbox checked={workflow && split === 'none'} disabled={split !== 'none'} onChange={setWorkflow} />
              {t.documents.test.workflow}
            </label>
          )}
        </div>
        <DropZone compact busy={busy} hint={t.documents.upload.desc} onFiles={(f) => void start(f)} />
        <Note>{t.documents.test.retention}</Note>
      </Card>

      {runs.length > 0 && (
        <ul className="flex gap-2 overflow-x-auto pb-1">
          {runs.map((r) => (
            <li
              key={r.id}
              className={cn(
                'flex shrink-0 items-center gap-1 rounded-[8px] border ps-3 pe-1',
                r.id === current?.id ? 'border-brand-500 bg-accent-soft' : 'border-line',
              )}
            >
              <button
                type="button"
                aria-pressed={r.id === current?.id}
                onClick={() => setSelected(r.id)}
                className="flex h-9 items-center gap-2 text-[12.5px] text-fg outline-none focus-visible:underline"
              >
                <span className="max-w-40 truncate" dir="auto">
                  {r.filename}
                </span>
                <RunBadge status={r.status} />
              </button>
              <Button
                variant="ghost"
                size="icon-sm"
                icon={<Trash2 />}
                aria-label={`${t.documents.test.deleteRun}: ${r.filename}`}
                title={t.documents.test.deleteRun}
                onClick={() => void remove(r)}
              />
            </li>
          ))}
        </ul>
      )}
      {current ? <RunView run={current} /> : <p className="py-8 text-center text-[13px] text-muted">{t.documents.test.noRuns}</p>}
    </div>
  )
}
