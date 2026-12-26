import { useCallback, useEffect, useRef, useState } from 'react'
import { FlaskConical, Files, Plus, ScanText, Table2, Trash2, X } from 'lucide-react'
import { useI18n } from '../../i18n'
import { useApi } from '../../lib/useApi'
import { api } from '../../lib/api'
import {
  boxOf,
  FIELD_KINDS,
  MARK_STATES,
  VALUE_TYPES,
  type DocField,
  type DocFile,
  type DocLabel,
  type DocProject,
  type FieldKind,
  type Polygon,
  type TableColumn,
  type ValueType,
} from '../../lib/documents'
import { cn, errorMessage, fmt } from '../../lib/utils'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { ConfirmDialog } from '../../components/ui/ConfirmDialog'
import { EmptyState, ErrorState } from '../../components/ui/EmptyState'
import { Field, Input, Select } from '../../components/ui/Field'
import { Modal } from '../../components/ui/Modal'
import { PageLoader } from '../../components/ui/Spinner'
import { Segmented } from '../../components/ui/Tabs'
import { useToast } from '../../components/ui/Toast'
import { base, IDENTIFIER, PageView, Thumbnail, UploadZone, usePolling, type Overlay } from './shared'

/** What the next box belongs to: a field, or one cell of a table field. */
type Target = { field: string; row: number | null; column: string | null }
type Words = { words: { content: string; polygon: Polygon }[] } | null

const same = (a: Target, l: DocLabel) => a.field === l.field_id && a.row === l.row && a.column === l.column
const keyOf = (l: DocLabel) => `${l.field_id}|${l.row ?? ''}|${l.column ?? ''}`

export function ExtractLabelTab({ project }: { project: DocProject }) {
  const { t } = useI18n()
  const toast = useToast()
  const fields = useApi<DocField[]>(`${base(project)}/fields`)
  const files = useApi<DocFile[]>(`${base(project)}/files`)
  const [fileId, setFileId] = useState<string | null>(null)
  const [adding, setAdding] = useState(false)
  const [deletingField, setDeletingField] = useState<DocField | null>(null)
  const [deletingFile, setDeletingFile] = useState<DocFile | null>(null)
  const [labelVersion, setLabelVersion] = useState(0)

  const list = files.data ?? []
  const file = list.find((f) => f.id === fileId) ?? list[0]

  if ((fields.loading && !fields.data) || (files.loading && !files.data)) return <PageLoader />
  if (fields.error || files.error) {
    return (
      <ErrorState
        message={fields.error ?? files.error ?? ''}
        onRetry={() => {
          void fields.reload()
          void files.reload()
        }}
        retryLabel={t.common.retry}
      />
    )
  }

  const removeFile = async () => {
    if (!deletingFile) return
    try {
      await api.del(`${base(project)}/files/${deletingFile.id}`)
      files.setData((l) => l?.filter((f) => f.id !== deletingFile.id))
    } catch (err) {
      toast.error(t.common.somethingWrong, errorMessage(err))
      throw err
    }
  }
  const removeField = async () => {
    if (!deletingField) return
    try {
      await api.del(`${base(project)}/fields/${deletingField.id}`)
      fields.setData((l) => l?.filter((f) => f.id !== deletingField.id))
      setLabelVersion((v) => v + 1)
      void files.reload()
    } catch (err) {
      toast.error(t.common.somethingWrong, errorMessage(err))
      throw err
    }
  }
  const toggleHeldOut = async (f: DocFile) => {
    try {
      files.setData(await api.patch<DocFile[]>(`${base(project)}/files`, { file_ids: [f.id], held_out: !f.held_out }))
    } catch (err) {
      toast.error(t.common.somethingWrong, errorMessage(err))
    }
  }

  return (
    <div className="space-y-4">
      <UploadZone
        compact
        project={project}
        onUploaded={(created) => {
          files.setData((l) => [...(l ?? []), ...created])
          if (created[0]) setFileId(created[0].id)
        }}
      />
      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_280px] xl:grid-cols-[170px_minmax(0,1fr)_290px]">
        <ul className="flex gap-2 overflow-auto lg:max-xl:col-span-2 xl:max-h-[78vh] xl:flex-col">
          {list.map((f) => (
            <li
              key={f.id}
              className={cn(
                'w-36 shrink-0 overflow-hidden rounded-[10px] border xl:w-auto',
                f.id === file?.id ? 'border-brand-500 ring-1 ring-brand-500 ring-inset' : 'border-line',
              )}
            >
              <button
                type="button"
                onClick={() => setFileId(f.id)}
                aria-pressed={f.id === file?.id}
                className="block w-full text-start outline-none focus-visible:ring-[3px] focus-visible:ring-(--wb-ring)"
              >
                <Thumbnail projectId={project.id} fileId={f.id} className="h-20 w-full" />
                <span className="block truncate px-2 pt-1.5 text-[12px] font-medium text-fg" title={f.filename} dir="auto">
                  {f.filename}
                </span>
              </button>
              <div className="flex items-center gap-0.5 ps-2 pe-1 pb-1">
                <span className={cn('flex-1 text-[11.5px]', f.label_count ? 'text-fg-2' : 'text-subtle')}>
                  {fmt(t.documents.fields.labelled, { n: f.label_count })}
                </span>
                <Button
                  variant="ghost"
                  size="icon-sm"
                  icon={<FlaskConical className={f.held_out ? 'text-brand-500' : undefined} />}
                  aria-pressed={f.held_out}
                  aria-label={f.held_out ? t.documents.files.unsetHeldOut : t.documents.files.setHeldOut}
                  title={`${f.held_out ? t.documents.files.unsetHeldOut : t.documents.files.setHeldOut}. ${t.documents.files.heldOutHint}`}
                  onClick={() => void toggleHeldOut(f)}
                />
                <Button
                  variant="ghost"
                  size="icon-sm"
                  icon={<Trash2 />}
                  aria-label={`${t.common.delete}: ${f.filename}`}
                  title={t.common.delete}
                  onClick={() => setDeletingFile(f)}
                />
              </div>
            </li>
          ))}
        </ul>
        {file ? (
          <Labeller
            key={`${file.id}-${labelVersion}`}
            project={project}
            file={file}
            fields={fields.data ?? []}
            onAddField={() => setAdding(true)}
            onDeleteField={setDeletingField}
            onCount={(n) => files.setData((l) => l?.map((f) => (f.id === file.id ? { ...f, label_count: n } : f)))}
          />
        ) : (
          <>
            <EmptyState compact icon={<Files />} title={t.documents.files.empty} />
            <FieldPanel fields={fields.data ?? []} onAdd={() => setAdding(true)} onDelete={setDeletingField} />
          </>
        )}
      </div>
      <AddFieldModal
        project={project}
        open={adding}
        onClose={() => setAdding(false)}
        onAdded={(f) => {
          fields.setData((l) => [...(l ?? []), f])
          setAdding(false)
        }}
      />
      <ConfirmDialog
        open={deletingField !== null}
        onClose={() => setDeletingField(null)}
        onConfirm={removeField}
        title={t.documents.fields.deleteTitle}
        description={deletingField ? fmt(t.documents.fields.deleteDesc, { name: deletingField.name }) : undefined}
      />
      <ConfirmDialog
        open={deletingFile !== null}
        onClose={() => setDeletingFile(null)}
        onConfirm={removeFile}
        title={t.documents.files.deleteTitle}
        description={fmt(t.documents.files.deleteDesc, { n: 1 })}
      />
    </div>
  )
}

function Labeller({
  project,
  file,
  fields,
  onAddField,
  onDeleteField,
  onCount,
}: {
  project: DocProject
  file: DocFile
  fields: DocField[]
  onAddField: () => void
  onDeleteField: (field: DocField) => void
  onCount: (n: number) => void
}) {
  const { t } = useI18n()
  const toast = useToast()
  const url = `${base(project)}/files/${file.id}`
  const loaded = useApi<DocLabel[]>(`${url}/labels`)
  const [labels, setLabels] = useState<DocLabel[]>([])
  const [target, setTarget] = useState<Target | null>(null)
  const [page, setPage] = useState(1)
  const [saving, setSaving] = useState<'saved' | 'saving' | 'failed' | null>(null)
  const words = useApi<Words>(`${url}/pages/${page}/words`)
  const [reading, setReading] = useState(false)
  const queue = useRef<Promise<void>>(Promise.resolve())
  const latest = useRef(0)

  useEffect(() => {
    if (loaded.data) setLabels(loaded.data)
  }, [loaded.data])
  usePolling(reading && !words.data, words.reload)
  useEffect(() => {
    if (words.data) setReading(false)
  }, [words.data])

  // Every change is saved right away, one request after the other, so the newest state always wins.
  const commit = useCallback(
    (next: DocLabel[]) => {
      setLabels(next)
      onCount(next.length)
      setSaving('saving')
      const turn = ++latest.current
      queue.current = queue.current.then(async () => {
        if (turn !== latest.current) return
        try {
          await api.put(`${url}/labels`, { labels: next })
          if (turn === latest.current) setSaving('saved')
        } catch (err) {
          setSaving('failed')
          toast.error(t.documents.fields.saveFailed, errorMessage(err))
        }
      })
    },
    [onCount, url, toast, t],
  )

  if (loaded.loading && !loaded.data) return <PageLoader />
  if (loaded.error) return <ErrorState message={loaded.error} onRetry={loaded.reload} retryLabel={t.common.retry} />

  const field = fields.find((f) => f.id === target?.field)
  const targetName = field && (target?.column ? `${field.name} · ${target.column}` : field.name)

  const draw = (box: { left: number; top: number; width: number; height: number }) => {
    if (!target || !field) return
    const [l, tp, r, b] = [box.left, box.top, Math.min(1, box.left + box.width), Math.min(1, box.top + box.height)]
    const polygon = [l, tp, r, tp, r, b, l, b]
    const inside = (words.data?.words ?? []).filter((w) => {
      const wb = boxOf(w.polygon)
      const x = wb.left + wb.width / 2
      const y = wb.top + wb.height / 2
      return x >= l && x <= r && y >= tp && y <= b
    })
    const old = labels.find((x) => same(target, x))
    const states = MARK_STATES[field.kind]
    const value = states ? (old?.value ?? states[0]) : inside.map((w) => w.content).join(' ') || (old?.value ?? '')
    commit([
      ...labels.filter((x) => !same(target, x)),
      { field_id: field.id, row: target.row, column: target.column, value, regions: [{ page, polygon }] },
    ])
  }

  const overlays: Overlay[] = labels.flatMap((x) => {
    const f = fields.find((y) => y.id === x.field_id)
    if (!f) return []
    return x.regions
      .filter((r) => r.page === page)
      .map((r, i) => ({
        key: `${keyOf(x)}#${i}`,
        ...boxOf(r.polygon),
        color: f.color,
        label: x.column ? `${f.name} · ${x.column} · ${(x.row ?? 0) + 1}` : f.name,
        active: target !== null && same(target, x),
      }))
  })

  const startReading = async () => {
    try {
      await api.post(`${url}/read`)
      setReading(true)
    } catch (err) {
      toast.error(t.common.somethingWrong, errorMessage(err))
    }
  }

  return (
    <>
      <PageView
        projectId={project.id}
        fileId={file.id}
        pageCount={file.pages.length}
        page={page}
        onPage={setPage}
        overlays={overlays}
        onSelect={(key) => {
          const found = labels.find((x) => key.startsWith(`${keyOf(x)}#`))
          if (found) setTarget({ field: found.field_id, row: found.row, column: found.column })
        }}
        onDraw={target && field ? draw : undefined}
        toolbar={
          <span className="flex flex-wrap items-center gap-2">
            <span>{targetName ? fmt(t.documents.fields.drawHint, { name: targetName }) : t.documents.fields.pickHint}</span>
            {project.reading_model_id && !words.data && (
              <Button
                variant="ghost"
                size="sm"
                icon={<ScanText />}
                loading={reading}
                title={t.documents.fields.readTextHint}
                onClick={() => void startReading()}
              >
                {reading ? t.documents.fields.reading : t.documents.fields.readText}
              </Button>
            )}
          </span>
        }
      />
      <FieldPanel
        fields={fields}
        onAdd={onAddField}
        onDelete={onDeleteField}
        labels={labels}
        target={target}
        onTarget={(next) => {
          setTarget(next)
          const region = labels.find((x) => same(next, x))?.regions[0]
          if (region) setPage(region.page)
        }}
        onChange={(changed, value) => commit(labels.map((x) => (same(changed, x) ? { ...x, value } : x)))}
        onClear={(cleared) => commit(labels.filter((x) => !same(cleared, x)))}
        status={saving && { saved: t.documents.fields.saved, saving: t.documents.fields.saving, failed: t.documents.fields.saveFailed }[saving]}
        failed={saving === 'failed'}
      />
    </>
  )
}

function FieldPanel({
  fields,
  onAdd,
  onDelete,
  labels = [],
  target,
  onTarget,
  onChange,
  onClear,
  status,
  failed,
}: {
  fields: DocField[]
  onAdd: () => void
  onDelete: (field: DocField) => void
  labels?: DocLabel[]
  target?: Target | null
  onTarget?: (target: Target) => void
  onChange?: (target: Target, value: string) => void
  onClear?: (target: Target) => void
  status?: string | null
  failed?: boolean
}) {
  const { t } = useI18n()
  return (
    <Card className="h-fit">
      <div className="flex items-center justify-between gap-2 border-b border-line py-2 ps-3.5 pe-2">
        <span className="text-[13px] font-semibold text-fg">{t.documents.fields.title}</span>
        <span
          role="status"
          className={cn('flex-1 text-end text-[12px]', failed ? 'text-red-600 dark:text-red-400' : 'text-muted')}
        >
          {status}
        </span>
        <Button variant="ghost" size="sm" icon={<Plus />} onClick={onAdd}>
          {t.documents.fields.add}
        </Button>
      </div>
      {fields.length === 0 && <p className="px-3.5 py-6 text-[13px] text-muted">{t.documents.fields.empty}</p>}
      <ul className="max-h-[70vh] divide-y divide-line overflow-auto">
        {fields.map((f) => {
          const own: Target = { field: f.id, row: null, column: null }
          const label = labels.find((x) => same(own, x))
          const active = target?.field === f.id
          return (
            <li key={f.id} className={cn('px-3 py-2', active && 'bg-accent-soft')}>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={!onTarget}
                  aria-pressed={active}
                  onClick={() =>
                    onTarget?.(f.kind === 'table' ? { field: f.id, row: 0, column: f.columns[0]!.name } : own)
                  }
                  className="flex min-w-0 flex-1 items-center gap-2 rounded-[5px] py-1 text-start outline-none focus-visible:ring-[3px] focus-visible:ring-(--wb-ring)"
                >
                  <span className="size-2.5 shrink-0 rounded-[3px]" style={{ background: f.color }} />
                  <span className="truncate font-mono text-[12.5px] font-medium text-fg">
                    <bdi dir="ltr">{f.name}</bdi>
                  </span>
                  <span className="shrink-0 text-[11.5px] text-subtle">
                    {f.kind === 'field' ? t.documents.fields.valueTypes[f.value_type] : t.documents.fields.kinds[f.kind]}
                  </span>
                </button>
                {label && (
                  <Button
                    variant="ghost"
                    size="icon-sm"
                    icon={<X />}
                    aria-label={`${t.documents.fields.clear}: ${f.name}`}
                    title={t.documents.fields.clear}
                    onClick={() => onClear?.(own)}
                  />
                )}
                <Button
                  variant="ghost"
                  size="icon-sm"
                  icon={<Trash2 />}
                  aria-label={`${t.common.delete}: ${f.name}`}
                  title={t.common.delete}
                  onClick={() => onDelete(f)}
                />
              </div>
              {label && f.kind === 'field' && (
                <ValueInput
                  value={label.value}
                  label={`${t.documents.fields.value}: ${f.name}`}
                  placeholder={t.documents.fields.value}
                  onSave={(v) => onChange?.(own, v)}
                />
              )}
              {label && MARK_STATES[f.kind] && (
                <Segmented
                  className="mt-1"
                  value={label.value}
                  onChange={(v) => onChange?.(own, v)}
                  items={MARK_STATES[f.kind]!.map((s) => ({
                    key: s,
                    label: t.documents.fields.states[s as keyof typeof t.documents.fields.states],
                  }))}
                />
              )}
              {f.kind === 'table' && active && onTarget && (
                <TableCells
                  field={f}
                  labels={labels.filter((x) => x.field_id === f.id)}
                  target={target}
                  onTarget={onTarget}
                  onChange={onChange}
                  onClear={onClear}
                />
              )}
            </li>
          )
        })}
      </ul>
    </Card>
  )
}

function TableCells({
  field,
  labels,
  target,
  onTarget,
  onChange,
  onClear,
}: {
  field: DocField
  labels: DocLabel[]
  target: Target
  onTarget: (target: Target) => void
  onChange?: (target: Target, value: string) => void
  onClear?: (target: Target) => void
}) {
  const { t } = useI18n()
  const rows = Math.max(1, (target.row ?? 0) + 1, ...labels.map((x) => (x.row ?? 0) + 1))
  return (
    <div className="mt-2 space-y-2">
      {Array.from({ length: rows }, (_, row) => (
        <div key={row} className="rounded-[8px] border border-line bg-surface p-2">
          <p className="mb-1 text-[11.5px] font-medium text-muted">{fmt(t.documents.fields.row, { n: row + 1 })}</p>
          {field.columns.map((c) => {
            const cell: Target = { field: field.id, row, column: c.name }
            const label = labels.find((x) => same(cell, x))
            const active = target.row === row && target.column === c.name
            return (
              <div key={c.name} className="py-0.5">
                <div className="flex items-center gap-1">
                  <button
                    type="button"
                    aria-pressed={active}
                    onClick={() => onTarget(cell)}
                    className={cn(
                      'min-w-0 flex-1 truncate rounded-[5px] px-1.5 py-1 text-start font-mono text-[12px] outline-none focus-visible:ring-[3px] focus-visible:ring-(--wb-ring)',
                      active ? 'bg-brand-500 text-white' : 'text-fg-2 hover:bg-surface-2',
                    )}
                  >
                    <bdi dir="ltr">{c.name}</bdi>
                  </button>
                  {label && (
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      icon={<X />}
                      aria-label={`${t.documents.fields.clear}: ${c.name}`}
                      title={t.documents.fields.clear}
                      onClick={() => onClear?.(cell)}
                    />
                  )}
                </div>
                {label && (
                  <ValueInput
                    value={label.value}
                    label={`${t.documents.fields.value}: ${c.name}`}
                    placeholder={t.documents.fields.value}
                    onSave={(v) => onChange?.(cell, v)}
                  />
                )}
              </div>
            )
          })}
        </div>
      ))}
      <Button
        variant="secondary"
        size="sm"
        icon={<Table2 />}
        onClick={() => onTarget({ field: field.id, row: rows, column: field.columns[0]!.name })}
      >
        {t.documents.fields.addRow}
      </Button>
    </div>
  )
}

/** Saves when the user leaves the box or presses Enter, not on every key. */
function ValueInput({
  value,
  label,
  placeholder,
  onSave,
}: {
  value: string
  label: string
  placeholder: string
  onSave: (value: string) => void
}) {
  const [text, setText] = useState(value)
  useEffect(() => setText(value), [value])
  return (
    <Input
      value={text}
      aria-label={label}
      placeholder={placeholder}
      maxLength={5000}
      className="mt-1"
      onChange={(e) => setText(e.target.value)}
      onBlur={() => text !== value && onSave(text)}
      onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()}
    />
  )
}

function AddFieldModal({
  project,
  open,
  onClose,
  onAdded,
}: {
  project: DocProject
  open: boolean
  onClose: () => void
  onAdded: (field: DocField) => void
}) {
  const { t } = useI18n()
  const toast = useToast()
  const [kind, setKind] = useState<FieldKind>('field')
  const [name, setName] = useState('')
  const [valueType, setValueType] = useState<ValueType>('string')
  const [columns, setColumns] = useState<TableColumn[]>([])
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!open) return
    setKind('field')
    setName('')
    setValueType('string')
    setColumns([{ name: '', value_type: 'string' }])
    setBusy(false)
  }, [open])

  const nameOk = IDENTIFIER.test(name.trim())
  const names = columns.map((c) => c.name.trim())
  const columnsOk = kind !== 'table' || (names.every((n) => IDENTIFIER.test(n)) && new Set(names).size === names.length)

  const submit = async () => {
    if (!nameOk || !columnsOk || busy) return
    setBusy(true)
    try {
      onAdded(
        await api.post<DocField>(`${base(project)}/fields`, {
          name: name.trim(),
          kind,
          value_type: kind === 'field' ? valueType : 'string',
          columns: kind === 'table' ? columns.map((c) => ({ ...c, name: c.name.trim() })) : [],
        }),
      )
    } catch (err) {
      toast.error(t.common.somethingWrong, errorMessage(err))
      setBusy(false)
    }
  }

  const typeOptions = VALUE_TYPES.map((v) => (
    <option key={v} value={v}>
      {t.documents.fields.valueTypes[v]}
    </option>
  ))
  const setColumn = (i: number, change: Partial<TableColumn>) =>
    setColumns((list) => list.map((c, k) => (k === i ? { ...c, ...change } : c)))

  return (
    <Modal
      open={open}
      onClose={onClose}
      locked={busy}
      title={t.documents.fields.add}
      onSubmit={submit}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            {t.common.cancel}
          </Button>
          <Button type="submit" loading={busy} disabled={!nameOk || !columnsOk}>
            {t.documents.fields.add}
          </Button>
        </>
      }
    >
      <Field label={t.common.name} hint={t.documents.types.hint}>
        {(id) => (
          <Input
            id={id}
            dir="ltr"
            value={name}
            maxLength={64}
            spellCheck={false}
            aria-invalid={(name !== '' && !nameOk) || undefined}
            onChange={(e) => setName(e.target.value)}
            placeholder={t.documents.fields.placeholder}
            className="font-mono text-[13px]"
          />
        )}
      </Field>
      <div className="space-y-1.5">
        <div className="text-[12.5px] font-medium text-fg-2">{t.documents.fields.kind}</div>
        <Segmented<FieldKind>
          value={kind}
          onChange={setKind}
          items={FIELD_KINDS.map((k) => ({ key: k, label: t.documents.fields.kinds[k] }))}
        />
        <p className="text-[12.5px] text-muted">{t.documents.fields.kindDesc[kind]}</p>
      </div>
      {kind === 'field' && (
        <Field label={t.documents.fields.valueType}>
          {(id) => (
            <Select id={id} value={valueType} onChange={(e) => setValueType(e.target.value as ValueType)}>
              {typeOptions}
            </Select>
          )}
        </Field>
      )}
      {kind === 'table' && (
        <div className="space-y-2">
          <div className="text-[12.5px] font-medium text-fg-2">{t.documents.fields.columns}</div>
          {columns.map((c, i) => (
            <div key={i} className="flex items-center gap-2">
              <Input
                dir="ltr"
                value={c.name}
                maxLength={64}
                aria-label={`${t.documents.fields.columns} ${i + 1}`}
                aria-invalid={(c.name !== '' && !IDENTIFIER.test(c.name.trim())) || undefined}
                onChange={(e) => setColumn(i, { name: e.target.value })}
                className="font-mono text-[13px]"
              />
              <div className="w-44 shrink-0">
                <Select
                  value={c.value_type}
                  aria-label={t.documents.fields.valueType}
                  onChange={(e) => setColumn(i, { value_type: e.target.value as ValueType })}
                >
                  {typeOptions}
                </Select>
              </div>
              <Button
                variant="ghost"
                size="icon"
                icon={<X />}
                disabled={columns.length === 1}
                aria-label={t.documents.fields.removeColumn}
                title={t.documents.fields.removeColumn}
                onClick={() => setColumns((list) => list.filter((_, k) => k !== i))}
              />
            </div>
          ))}
          <Button
            variant="secondary"
            size="sm"
            icon={<Plus />}
            onClick={() => setColumns((list) => [...list, { name: '', value_type: 'string' }])}
          >
            {t.documents.fields.addColumn}
          </Button>
        </div>
      )}
    </Modal>
  )
}
