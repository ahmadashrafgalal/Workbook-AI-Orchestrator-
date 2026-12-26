import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useI18n } from '../../i18n'
import { useAuth } from '../../context/auth'
import { useApi } from '../../lib/useApi'
import { api } from '../../lib/api'
import type { DocProject, DocType } from '../../lib/documents'
import type { Model } from '../../lib/types'
import { errorMessage, fmt } from '../../lib/utils'
import { Button } from '../../components/ui/Button'
import { Card, CardBody, CardFooter, CardHeader } from '../../components/ui/Card'
import { ConfirmDialog } from '../../components/ui/ConfirmDialog'
import { ErrorState } from '../../components/ui/EmptyState'
import { Field, Input, Select, Textarea } from '../../components/ui/Field'
import { useToast } from '../../components/ui/Toast'
import { base } from './shared'

const asPercent = (v: number) => String(Math.round(v * 1000) / 10)
const parse = (v: string) => {
  const n = Number(v)
  return v.trim() !== '' && n >= 0 && n <= 100 ? n / 100 : null
}

export function SettingsTab({ project, onSaved }: { project: DocProject; onSaved: (p: DocProject) => void }) {
  const { t } = useI18n()
  const { can } = useAuth()
  const toast = useToast()
  const navigate = useNavigate()
  const readers = useApi<Model[]>('/api/models?type=ocr')
  const [name, setName] = useState(project.name)
  const [description, setDescription] = useState(project.description)
  const [reader, setReader] = useState(project.reading_model_id ?? '')
  const [limit, setLimit] = useState(asPercent(project.min_confidence))
  const [busy, setBusy] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const minConfidence = parse(limit)

  const save = async () => {
    if (!name.trim() || minConfidence === null) return
    setBusy(true)
    try {
      onSaved(
        await api.patch<DocProject>(base(project), {
          name: name.trim(),
          description: description.trim(),
          reading_model_id: reader || null,
          min_confidence: minConfidence,
        }),
      )
      toast.success(t.common.saved)
    } catch (err) {
      toast.error(t.common.somethingWrong, errorMessage(err))
    } finally {
      setBusy(false)
    }
  }
  const remove = async () => {
    try {
      await api.del(base(project))
      toast.success(t.common.deleted)
      navigate('/documents', { replace: true })
    } catch (err) {
      toast.error(t.common.somethingWrong, errorMessage(err))
      throw err
    }
  }

  return (
    <div className="max-w-3xl space-y-6">
      <Card>
        <CardHeader title={t.documents.settings.general} />
        <CardBody className="space-y-4">
          <Field label={t.common.name}>
            {(id) => <Input id={id} value={name} maxLength={200} onChange={(e) => setName(e.target.value)} />}
          </Field>
          <Field label={t.common.description} optional={t.common.optional}>
            {(id) => <Textarea id={id} rows={2} value={description} onChange={(e) => setDescription(e.target.value)} />}
          </Field>
          <Field
            label={t.documents.readingModel}
            hint={t.documents.readingModelHint}
            error={readers.error ?? undefined}
            aside={
              can('providers:manage') ? (
                <Link to="/models" className="text-[12.5px] font-medium text-accent-fg hover:underline">
                  {t.models.addModel}
                </Link>
              ) : undefined
            }
          >
            {(id) => (
              <Select id={id} value={reader} onChange={(e) => setReader(e.target.value)}>
                <option value="">{t.documents.noReadingModel}</option>
                {(readers.data ?? []).map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.label} — {m.provider_name}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          <Field
            label={`${t.documents.settings.minConfidence} (%)`}
            hint={
              project.kind === 'classification'
                ? t.documents.settings.minConfidenceClassification
                : t.documents.settings.minConfidenceExtraction
            }
          >
            {(id) => (
              <Input
                id={id}
                type="number"
                min={0}
                max={100}
                step={0.1}
                value={limit}
                aria-invalid={minConfidence === null || undefined}
                onChange={(e) => setLimit(e.target.value)}
                className="max-w-32"
              />
            )}
          </Field>
        </CardBody>
        <CardFooter>
          <Button loading={busy} disabled={!name.trim() || minConfidence === null} onClick={() => void save()}>
            {t.common.saveChanges}
          </Button>
        </CardFooter>
      </Card>
      {project.kind === 'classification' && <Routing project={project} />}
      <Card>
        <CardHeader
          title={t.documents.settings.delete}
          description={t.documents.settings.deleteDesc}
          actions={
            <Button variant="danger" onClick={() => setDeleting(true)}>
              {t.common.delete}
            </Button>
          }
        />
      </Card>
      <ConfirmDialog
        open={deleting}
        onClose={() => setDeleting(false)}
        onConfirm={remove}
        title={t.documents.settings.delete}
        description={fmt(t.documents.settings.deleteConfirm, { name: project.name })}
        confirmText={project.name}
      />
    </div>
  )
}

/** type -> extraction project, with an optional stricter or looser limit per type. */
function Routing({ project }: { project: DocProject }) {
  const { t } = useI18n()
  const toast = useToast()
  const types = useApi<DocType[]>(`${base(project)}/types`)
  const targets = useApi<DocProject[]>('/api/documents/projects?kind=extraction')
  const failed = types.error ?? targets.error
  if (failed) {
    return (
      <ErrorState
        message={failed}
        onRetry={() => {
          void types.reload()
          void targets.reload()
        }}
        retryLabel={t.common.retry}
      />
    )
  }
  if (!types.data?.length) return null

  const patch = async (type: DocType, body: Partial<DocType>) => {
    try {
      const saved = await api.patch<DocType>(`${base(project)}/types/${type.id}`, body)
      types.setData((list) => list?.map((x) => (x.id === saved.id ? saved : x)))
      toast.success(t.common.saved)
    } catch (err) {
      toast.error(t.common.somethingWrong, errorMessage(err))
    }
  }

  return (
    <Card className="overflow-hidden">
      <CardHeader title={t.documents.settings.routing} description={t.documents.settings.routingDesc} />
      <div className="overflow-x-auto border-t border-line">
        <table className="wb-table">
          <thead>
            <tr>
              <th>{t.documents.settings.colType}</th>
              <th>{t.documents.settings.colExtraction}</th>
              <th>{t.documents.settings.colLimit} (%)</th>
            </tr>
          </thead>
          <tbody>
            {types.data.map((x) => (
              <tr key={x.id}>
                <td className="font-mono text-[12.5px]">
                  <bdi dir="ltr">{x.name}</bdi>
                </td>
                <td className="min-w-52">
                  <Select
                    value={x.extraction_project_id ?? ''}
                    aria-label={`${t.documents.settings.colExtraction}: ${x.name}`}
                    onChange={(e) => void patch(x, { extraction_project_id: e.target.value || null })}
                  >
                    <option value="">{t.documents.settings.noExtraction}</option>
                    {(targets.data ?? []).map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name}
                        {p.active_model ? '' : ` (${t.documents.noModelInUse})`}
                      </option>
                    ))}
                  </Select>
                </td>
                <td className="w-40">
                  <LimitInput
                    value={x.min_confidence}
                    label={`${t.documents.settings.colLimit}: ${x.name}`}
                    placeholder={fmt(t.documents.settings.projectDefault, { n: asPercent(project.min_confidence) })}
                    onSave={(v) => void patch(x, { min_confidence: v })}
                  />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  )
}

function LimitInput({
  value,
  label,
  placeholder,
  onSave,
}: {
  value: number | null
  label: string
  placeholder: string
  onSave: (value: number | null) => void
}) {
  const shown = value === null ? '' : asPercent(value)
  const [text, setText] = useState(shown)
  useEffect(() => setText(shown), [shown])
  const parsed = parse(text)
  const invalid = text.trim() !== '' && parsed === null
  return (
    <Input
      type="number"
      min={0}
      max={100}
      step={0.1}
      value={text}
      aria-label={label}
      aria-invalid={invalid || undefined}
      placeholder={placeholder}
      onChange={(e) => setText(e.target.value)}
      onBlur={() => !invalid && text !== shown && onSave(text.trim() === '' ? null : parsed)}
      onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()}
    />
  )
}
