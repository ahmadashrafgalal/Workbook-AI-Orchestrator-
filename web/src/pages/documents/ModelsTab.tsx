import { Fragment, useEffect, useState } from 'react'
import { BrainCircuit, CircleCheck, CircleDashed, Sparkles, Trash2 } from 'lucide-react'
import { useI18n } from '../../i18n'
import { useApi } from '../../lib/useApi'
import { api } from '../../lib/api'
import type { DocModel, DocProject, Readiness } from '../../lib/documents'
import { cn, errorMessage, fmt, formatDateTime } from '../../lib/utils'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { Card, CardBody, CardHeader } from '../../components/ui/Card'
import { ConfirmDialog } from '../../components/ui/ConfirmDialog'
import { EmptyState, ErrorState } from '../../components/ui/EmptyState'
import { Checkbox, Field, Input, Textarea } from '../../components/ui/Field'
import { Modal } from '../../components/ui/Modal'
import { PageLoader } from '../../components/ui/Spinner'
import { useToast } from '../../components/ui/Toast'
import { base, IDENTIFIER, usePolling, useWarning } from './shared'

const TONE = { training: 'info', ready: 'success', failed: 'danger' } as const
const title = (m: DocModel) => `${m.name} v${m.version}`

export function ModelsTab({ project, onChanged }: { project: DocProject; onChanged: () => void }) {
  const { t, locale } = useI18n()
  const toast = useToast()
  const [showAll, setShowAll] = useState(false)
  const models = useApi<DocModel[]>(`/api/documents/models${showAll ? '' : `?project_id=${project.id}`}`)
  const readiness = useApi<Readiness>(`${base(project)}/readiness`)
  const [training, setTraining] = useState(false)
  const [details, setDetails] = useState<string | null>(null)
  const [deleting, setDeleting] = useState<DocModel | null>(null)

  const list = models.data ?? []
  const busy = list.some((m) => m.status === 'training')
  usePolling(busy, models.reload)
  useEffect(() => {
    if (!busy) onChanged()
    // Only when a training ends: the page header shows the model in use.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [busy])

  const activate = async (m: DocModel) => {
    try {
      await api.post(`/api/documents/models/${m.id}/activate`)
      toast.success(fmt(t.documents.models.nowInUse, { name: title(m) }))
      await models.reload()
      onChanged()
    } catch (err) {
      toast.error(t.common.somethingWrong, errorMessage(err))
    }
  }
  const remove = async () => {
    if (!deleting) return
    try {
      await api.del(`/api/documents/models/${deleting.id}`)
      await models.reload()
    } catch (err) {
      toast.error(t.common.somethingWrong, errorMessage(err))
      throw err
    }
  }

  const ready = readiness.data
  const problems = ready ? [...(ready.reading_model ? [] : ['no_reading_model']), ...ready.problems] : []

  return (
    <div className="space-y-5">
      <Card>
        <CardHeader
          title={t.documents.models.readiness}
          actions={
            <Button
              icon={<Sparkles />}
              disabled={!ready || problems.length > 0 || list.some((m) => m.project_id === project.id && m.status === 'training')}
              onClick={() => setTraining(true)}
            >
              {t.documents.models.train}
            </Button>
          }
        />
        <CardBody className="space-y-3">
          {readiness.error && <p className="text-[13px] text-red-600 dark:text-red-400">{readiness.error}</p>}
          {ready && problems.length === 0 && (
            <p className="flex items-center gap-2 text-[13px] text-fg-2">
              <CircleCheck className="size-4 text-emerald-500" />
              {t.documents.models.ready}
            </p>
          )}
          {problems.map((p) => (
            <p key={p} className="flex items-center gap-2 text-[13px] text-fg-2">
              <CircleDashed className="size-4 shrink-0 text-amber-500" />
              {fmt((t.documents.models.problems as Record<string, string>)[p] ?? p, { n: ready?.minimum ?? 5 })}
            </p>
          ))}
          {ready && ready.items.length > 0 && (
            <ul className="grid gap-x-8 gap-y-1.5 border-t border-line pt-3 text-[12.5px] sm:grid-cols-2">
              {ready.items.map((i) => (
                <li key={i.name} className="flex items-center justify-between gap-3">
                  <span className="truncate text-fg-2" dir="auto">
                    {project.kind === 'classification' ? i.name : t.documents.models.labelledFiles}
                  </span>
                  <span className={cn('shrink-0 tabular-nums', i.samples >= ready.minimum ? 'text-muted' : 'text-amber-700 dark:text-amber-400')}>
                    {fmt(t.documents.models.samples, { n: i.samples, min: ready.minimum })}
                    {i.held_out > 0 && ` · ${fmt(t.documents.models.testOnly, { n: i.held_out })}`}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </CardBody>
      </Card>

      <label className="flex w-fit cursor-pointer items-center gap-2 text-[13px] text-fg-2">
        <Checkbox checked={showAll} onChange={setShowAll} />
        {t.documents.models.showAll}
      </label>

      {models.loading && !models.data ? (
        <PageLoader />
      ) : models.error ? (
        <ErrorState message={models.error} onRetry={models.reload} retryLabel={t.common.retry} />
      ) : list.length === 0 ? (
        <EmptyState icon={<BrainCircuit />} title={t.documents.models.empty} description={t.documents.models.emptyDesc} />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="wb-table">
              <thead>
                <tr>
                  <th>{t.documents.models.colModel}</th>
                  {showAll && <th>{t.documents.models.colProject}</th>}
                  <th>{t.documents.models.colStatus}</th>
                  <th>{t.documents.models.colQuality}</th>
                  <th className="max-md:hidden">{t.documents.models.colTrained}</th>
                  <th>
                    <span className="sr-only">{t.common.actions}</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {list.map((m) => (
                  <Fragment key={m.id}>
                    <tr>
                      <td>
                        <span className="font-mono text-[12.5px] font-medium text-fg">
                          <bdi dir="ltr">{title(m)}</bdi>
                        </span>
                        {m.description && (
                          <span className="block max-w-xs truncate text-[12px] text-muted" dir="auto">
                            {m.description}
                          </span>
                        )}
                      </td>
                      {showAll && <td dir="auto">{m.project_name}</td>}
                      <td>
                        <div className="flex flex-wrap items-center gap-1.5">
                          <Badge tone={TONE[m.status]} dot>
                            {t.documents.models.statuses[m.status]}
                          </Badge>
                          {m.is_active && <Badge tone="brand">{t.documents.models.inUse}</Badge>}
                        </div>
                        {m.status === 'training' && (
                          <span className="text-[12px] text-muted tabular-nums">
                            {fmt(t.documents.models.progress, { done: m.pages_done, total: m.pages_total })}
                          </span>
                        )}
                        {m.error && (
                          <span className="block max-w-sm text-[12px] whitespace-normal text-red-600 dark:text-red-400">
                            {m.error}
                          </span>
                        )}
                      </td>
                      <td className="tabular-nums">
                        {m.metrics ? (
                          <button
                            type="button"
                            aria-expanded={details === m.id}
                            onClick={() => setDetails(details === m.id ? null : m.id)}
                            className="rounded-[4px] text-accent-fg outline-none hover:underline focus-visible:ring-[3px] focus-visible:ring-(--wb-ring)"
                          >
                            {fmt(t.documents.models.score, {
                              correct: m.metrics.correct,
                              total: m.metrics.labels ?? m.metrics.samples,
                            })}
                          </button>
                        ) : (
                          <span className="text-subtle">—</span>
                        )}
                      </td>
                      <td className="whitespace-nowrap text-muted max-md:hidden">{formatDateTime(m.trained_at, locale)}</td>
                      <td>
                        <div className="flex items-center justify-end gap-1">
                          {m.status === 'ready' && !m.is_active && (
                            <Button variant="secondary" size="sm" onClick={() => void activate(m)}>
                              {t.documents.models.use}
                            </Button>
                          )}
                          {!m.is_active && (
                            <Button
                              variant="danger-soft"
                              size="icon-sm"
                              icon={<Trash2 />}
                              aria-label={`${t.common.delete}: ${title(m)}`}
                              title={t.common.delete}
                              onClick={() => setDeleting(m)}
                            />
                          )}
                        </div>
                      </td>
                    </tr>
                    {details === m.id && m.metrics && (
                      <tr>
                        <td colSpan={showAll ? 6 : 5} className="bg-surface-2/50 py-3">
                          <Metrics model={m} />
                        </td>
                      </tr>
                    )}
                  </Fragment>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      <TrainModal
        project={project}
        open={training}
        suggested={list.find((m) => m.project_id === project.id)?.name ?? project.slug}
        onClose={() => setTraining(false)}
        onStarted={() => {
          setTraining(false)
          void models.reload()
        }}
      />
      <ConfirmDialog
        open={deleting !== null}
        onClose={() => setDeleting(null)}
        onConfirm={remove}
        title={t.documents.models.deleteTitle}
        description={deleting ? fmt(t.documents.models.deleteDesc, { name: title(deleting) }) : undefined}
      />
    </div>
  )
}

function Metrics({ model }: { model: DocModel }) {
  const { t } = useI18n()
  const warning = useWarning()
  const m = model.metrics!
  const rows = m.types
    ? Object.entries(m.types).map(([name, s]) => ({
        name,
        correct: s.correct,
        total: s.samples,
        note: Object.entries(s.predicted)
          .filter(([other]) => other !== name)
          .map(([other, n]) => fmt(t.documents.models.predictedAs, { name: other, n }))
          .join(' · '),
      }))
    : Object.entries(m.fields ?? {}).map(([name, s]) => ({ name, correct: s.correct, total: s.labels, note: '' }))
  return (
    <div className="space-y-2 text-[12.5px]">
      <p className="text-muted">{fmt(t.documents.models.qualityHint, { n: m.folds })}</p>
      <ul className="max-w-xl space-y-1">
        {rows.map((r) => (
          <li key={r.name} className="flex flex-wrap items-baseline gap-x-3">
            <bdi dir="ltr" className="min-w-40 font-mono text-fg-2">
              {r.name}
            </bdi>
            <span className={cn('tabular-nums', r.correct < r.total && 'text-amber-700 dark:text-amber-400')}>
              {fmt(t.documents.models.score, { correct: r.correct, total: r.total })}
            </span>
            {r.note && <span className="text-muted">{r.note}</span>}
          </li>
        ))}
      </ul>
      {m.held_out && (
        <p className="text-fg-2">
          {fmt(t.documents.models.heldOut, { correct: m.held_out.correct, total: m.held_out.labels ?? m.held_out.samples })}
        </p>
      )}
      {!!m.files_without_text?.length && (
        <p className="text-amber-700 dark:text-amber-400">
          {fmt(t.documents.models.withoutText, { n: m.files_without_text.length })}
        </p>
      )}
      {m.warnings?.map((w, i) => (
        <p key={i} className="text-amber-700 dark:text-amber-400">
          {warning(w)}
        </p>
      ))}
    </div>
  )
}

function TrainModal({
  project,
  open,
  suggested,
  onClose,
  onStarted,
}: {
  project: DocProject
  open: boolean
  suggested: string
  onClose: () => void
  onStarted: () => void
}) {
  const { t } = useI18n()
  const toast = useToast()
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    if (!open) return
    setName(suggested)
    setDescription('')
    setBusy(false)
  }, [open, suggested])
  const valid = IDENTIFIER.test(name.trim())

  const submit = async () => {
    if (!valid || busy) return
    setBusy(true)
    try {
      await api.post(`${base(project)}/models`, { name: name.trim(), description: description.trim() })
      toast.success(t.documents.models.started)
      onStarted()
    } catch (err) {
      toast.error(t.common.somethingWrong, errorMessage(err))
      setBusy(false)
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      locked={busy}
      size="sm"
      title={t.documents.models.trainTitle}
      onSubmit={submit}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            {t.common.cancel}
          </Button>
          <Button type="submit" loading={busy} disabled={!valid}>
            {t.documents.models.train}
          </Button>
        </>
      }
    >
      <Field label={t.documents.models.modelId} hint={t.documents.models.modelIdHint}>
        {(id) => (
          <Input
            id={id}
            dir="ltr"
            value={name}
            maxLength={64}
            spellCheck={false}
            aria-invalid={(name !== '' && !valid) || undefined}
            onChange={(e) => setName(e.target.value)}
            className="font-mono text-[13px]"
          />
        )}
      </Field>
      <Field label={t.common.description} optional={t.common.optional}>
        {(id) => <Textarea id={id} rows={2} value={description} onChange={(e) => setDescription(e.target.value)} />}
      </Field>
    </Modal>
  )
}
