import { useEffect, useMemo, useState } from 'react'
import { Files, FlaskConical, FolderInput, Pencil, Plus, Trash2 } from 'lucide-react'
import { useI18n } from '../../i18n'
import { useApi } from '../../lib/useApi'
import { api } from '../../lib/api'
import type { DocFile, DocProject, DocType } from '../../lib/documents'
import { cn, errorMessage, fmt } from '../../lib/utils'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { ConfirmDialog } from '../../components/ui/ConfirmDialog'
import { EmptyState, ErrorState } from '../../components/ui/EmptyState'
import { Checkbox, Field, Input, Select } from '../../components/ui/Field'
import { Modal } from '../../components/ui/Modal'
import { PageLoader } from '../../components/ui/Spinner'
import { useToast } from '../../components/ui/Toast'
import { base, IDENTIFIER, Note, PageView, Thumbnail, UploadZone } from './shared'

const MINIMUM = 5
type Group = 'all' | 'none' | (string & {})

export function ClassifyLabelTab({ project }: { project: DocProject }) {
  const { t } = useI18n()
  const toast = useToast()
  const types = useApi<DocType[]>(`${base(project)}/types`)
  const files = useApi<DocFile[]>(`${base(project)}/files`)
  const [group, setGroup] = useState<Group>('all')
  const [selected, setSelected] = useState<Set<string>>(new Set())
  const [editing, setEditing] = useState<DocType | 'new' | null>(null)
  const [deletingType, setDeletingType] = useState<DocType | null>(null)
  const [deletingFiles, setDeletingFiles] = useState(false)
  const [preview, setPreview] = useState<DocFile | null>(null)

  const all = useMemo(() => files.data ?? [], [files.data])
  const shown = useMemo(
    () => all.filter((f) => group === 'all' || (group === 'none' ? !f.doc_type_id : f.doc_type_id === group)),
    [all, group],
  )
  useEffect(() => setSelected(new Set()), [group])

  if ((types.loading && !types.data) || (files.loading && !files.data)) return <PageLoader />
  if (types.error || files.error) {
    return (
      <ErrorState
        message={types.error ?? files.error ?? ''}
        onRetry={() => {
          void types.reload()
          void files.reload()
        }}
        retryLabel={t.common.retry}
      />
    )
  }

  const typeList = types.data ?? []
  const typeName = new Map(typeList.map((x) => [x.id, x.name]))
  const current = typeList.find((x) => x.id === group)
  const training = (id: string) => all.filter((f) => f.doc_type_id === id && !f.held_out).length

  const patch = async (body: { doc_type_id?: string | null; held_out?: boolean }) => {
    try {
      files.setData(await api.patch<DocFile[]>(`${base(project)}/files`, { file_ids: [...selected], ...body }))
      setSelected(new Set())
    } catch (err) {
      toast.error(t.common.somethingWrong, errorMessage(err))
    }
  }

  const addOther = async () => {
    try {
      const created = await api.post<DocType>(`${base(project)}/types`, { name: 'other' })
      types.setData((list) => [...(list ?? []), created])
      setGroup(created.id)
    } catch (err) {
      toast.error(t.common.somethingWrong, errorMessage(err))
    }
  }

  const removeFiles = async () => {
    try {
      for (const id of selected) await api.del(`${base(project)}/files/${id}`)
      toast.success(t.common.deleted)
    } catch (err) {
      toast.error(t.common.somethingWrong, errorMessage(err))
      throw err
    } finally {
      setSelected(new Set())
      await files.reload()
    }
  }

  const removeType = async () => {
    if (!deletingType) return
    try {
      await api.del(`${base(project)}/types/${deletingType.id}`)
      if (group === deletingType.id) setGroup('all')
      await Promise.all([types.reload(), files.reload()])
    } catch (err) {
      toast.error(t.common.somethingWrong, errorMessage(err))
      throw err
    }
  }

  const toggle = (id: string) =>
    setSelected((s) => {
      const next = new Set(s)
      if (!next.delete(id)) next.add(id)
      return next
    })
  const chosen = all.filter((f) => selected.has(f.id))

  return (
    <div className="grid gap-5 lg:grid-cols-[250px_minmax(0,1fr)]">
      <div className="space-y-3">
        <Card className="p-2">
          <GroupButton active={group === 'all'} onClick={() => setGroup('all')} label={t.documents.files.all} count={all.length} />
          <GroupButton
            active={group === 'none'}
            onClick={() => setGroup('none')}
            label={t.documents.files.unassigned}
            count={all.filter((f) => !f.doc_type_id).length}
          />
          <div className="mt-2 flex items-center justify-between border-t border-line px-2 pt-2 pb-1">
            <span className="text-[12px] font-medium text-muted">{t.documents.types.title}</span>
            <Button variant="ghost" size="sm" icon={<Plus />} onClick={() => setEditing('new')}>
              {t.documents.types.add}
            </Button>
          </div>
          {typeList.map((x) => (
            <div key={x.id} className="group flex items-center">
              <GroupButton
                active={group === x.id}
                onClick={() => setGroup(x.id)}
                label={x.name}
                count={`${training(x.id)}/${MINIMUM}`}
                done={training(x.id) >= MINIMUM}
                mono
              />
              <Button
                variant="ghost"
                size="icon-sm"
                icon={<Pencil />}
                onClick={() => setEditing(x)}
                aria-label={`${t.documents.types.rename}: ${x.name}`}
                title={t.documents.types.rename}
              />
              <Button
                variant="ghost"
                size="icon-sm"
                icon={<Trash2 />}
                onClick={() => setDeletingType(x)}
                aria-label={`${t.common.delete}: ${x.name}`}
                title={t.common.delete}
              />
            </div>
          ))}
          <p className="px-2 pt-2 pb-1 text-[12px] text-subtle">{fmt(t.documents.types.minimum, { n: MINIMUM })}</p>
        </Card>
        {typeList.length > 0 && !typeList.some((x) => x.name === 'other') && (
          <div className="space-y-2 px-1">
            <Note>{t.documents.types.other}</Note>
            <Button variant="secondary" size="sm" onClick={() => void addOther()}>
              {t.documents.types.addOther}
            </Button>
          </div>
        )}
      </div>

      <div className="min-w-0 space-y-4">
        <UploadZone
          project={project}
          typeId={current?.id}
          typeName={current?.name}
          onUploaded={(created) => files.setData((list) => [...(list ?? []), ...created])}
        />
        {shown.length > 0 && (
          <div className="flex min-h-8 flex-wrap items-center gap-2 text-[12.5px]">
            {selected.size === 0 ? (
              <Button variant="ghost" size="sm" onClick={() => setSelected(new Set(shown.map((f) => f.id)))}>
                {t.documents.files.selectAll}
              </Button>
            ) : (
              <>
                <span className="font-medium text-fg tabular-nums">
                  {fmt(t.documents.files.selected, { n: selected.size })}
                </span>
                <Button variant="ghost" size="sm" onClick={() => setSelected(new Set())}>
                  {t.documents.files.clear}
                </Button>
                <div className="w-48">
                  <Select
                    value=""
                    aria-label={t.documents.files.assign}
                    onChange={(e) => void patch({ doc_type_id: e.target.value === 'none' ? null : e.target.value })}
                  >
                    <option value="" disabled>
                      {t.documents.files.assign}
                    </option>
                    {typeList.map((x) => (
                      <option key={x.id} value={x.id}>
                        {x.name}
                      </option>
                    ))}
                    <option value="none">{t.documents.files.removeType}</option>
                  </Select>
                </div>
                <Button
                  variant="secondary"
                  size="sm"
                  icon={chosen.every((f) => f.held_out) ? <FolderInput /> : <FlaskConical />}
                  title={t.documents.files.heldOutHint}
                  onClick={() => void patch({ held_out: !chosen.every((f) => f.held_out) })}
                >
                  {chosen.every((f) => f.held_out) ? t.documents.files.unsetHeldOut : t.documents.files.setHeldOut}
                </Button>
                <Button variant="danger-soft" size="sm" icon={<Trash2 />} onClick={() => setDeletingFiles(true)}>
                  {t.common.delete}
                </Button>
              </>
            )}
          </div>
        )}
        {shown.length === 0 ? (
          <EmptyState compact icon={<Files />} title={t.documents.files.empty} />
        ) : (
          <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-4">
            {shown.map((f) => (
              <li
                key={f.id}
                className={cn(
                  'relative overflow-hidden rounded-[10px] border bg-surface',
                  selected.has(f.id) ? 'border-brand-500 ring-1 ring-brand-500' : 'border-line',
                )}
              >
                <button
                  type="button"
                  onClick={() => setPreview(f)}
                  aria-label={`${t.common.open}: ${f.filename}`}
                  className="block w-full outline-none focus-visible:ring-[3px] focus-visible:ring-(--wb-ring)"
                >
                  <Thumbnail projectId={project.id} fileId={f.id} className="h-32 w-full" />
                </button>
                <Checkbox
                  checked={selected.has(f.id)}
                  onChange={() => toggle(f.id)}
                  aria-label={fmt(t.documents.files.select, { name: f.filename })}
                  className="absolute start-2 top-2"
                />
                <div className="space-y-1 border-t border-line px-2.5 py-2">
                  <p className="truncate text-[12.5px] font-medium text-fg" title={f.filename} dir="auto">
                    {f.filename}
                  </p>
                  <div className="flex min-h-[22px] flex-wrap items-center gap-1.5 text-[12px] text-muted">
                    {f.doc_type_id ? (
                      <bdi dir="ltr" className="truncate">
                        {typeName.get(f.doc_type_id)}
                      </bdi>
                    ) : (
                      t.documents.files.unassigned
                    )}
                    {f.held_out && <Badge tone="info">{t.documents.files.heldOut}</Badge>}
                    {f.pages.length > 1 && <span>{fmt(t.documents.files.pages, { n: f.pages.length })}</span>}
                  </div>
                </div>
              </li>
            ))}
          </ul>
        )}
        {all.length > 0 && <Note>{t.documents.files.heldOutHint}</Note>}
      </div>

      <TypeModal
        project={project}
        editing={editing}
        onClose={() => setEditing(null)}
        onSaved={(saved) => {
          types.setData((list) =>
            list?.some((x) => x.id === saved.id) ? list.map((x) => (x.id === saved.id ? saved : x)) : [...(list ?? []), saved],
          )
          setEditing(null)
          setGroup(saved.id)
        }}
      />
      <PreviewModal project={project} file={preview} onClose={() => setPreview(null)} />
      <ConfirmDialog
        open={deletingType !== null}
        onClose={() => setDeletingType(null)}
        onConfirm={removeType}
        title={t.documents.types.deleteTitle}
        description={deletingType ? fmt(t.documents.types.deleteDesc, { name: deletingType.name }) : undefined}
      />
      <ConfirmDialog
        open={deletingFiles}
        onClose={() => setDeletingFiles(false)}
        onConfirm={removeFiles}
        title={t.documents.files.deleteTitle}
        description={fmt(t.documents.files.deleteDesc, { n: selected.size })}
      />
    </div>
  )
}

function GroupButton({
  active,
  onClick,
  label,
  count,
  done,
  mono,
}: {
  active: boolean
  onClick: () => void
  label: string
  count: number | string
  done?: boolean
  mono?: boolean
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      title={label}
      className={cn(
        'flex h-8 min-w-0 flex-1 items-center justify-between gap-2 rounded-[7px] px-2 text-[13px] outline-none focus-visible:ring-[3px] focus-visible:ring-(--wb-ring)',
        mono ? 'font-mono text-[12px]' : 'w-full',
        active ? 'bg-accent-soft text-accent-fg' : 'text-fg-2 hover:bg-surface-2',
      )}
    >
      <span className="truncate" dir={mono ? 'ltr' : undefined}>
        {label}
      </span>
      <span
        className={cn('text-[12px] tabular-nums', done ? 'text-emerald-600 dark:text-emerald-400' : 'text-muted')}
        dir="ltr"
      >
        {count}
      </span>
    </button>
  )
}

function TypeModal({
  project,
  editing,
  onClose,
  onSaved,
}: {
  project: DocProject
  editing: DocType | 'new' | null
  onClose: () => void
  onSaved: (type: DocType) => void
}) {
  const { t } = useI18n()
  const toast = useToast()
  const [name, setName] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    setName(editing && editing !== 'new' ? editing.name : '')
    setBusy(false)
  }, [editing])
  const valid = IDENTIFIER.test(name.trim())

  const submit = async () => {
    if (!valid || busy || !editing) return
    setBusy(true)
    try {
      const body = { name: name.trim() }
      onSaved(
        editing === 'new'
          ? await api.post<DocType>(`${base(project)}/types`, body)
          : await api.patch<DocType>(`${base(project)}/types/${editing.id}`, body),
      )
    } catch (err) {
      toast.error(t.common.somethingWrong, errorMessage(err))
      setBusy(false)
    }
  }

  return (
    <Modal
      open={editing !== null}
      onClose={onClose}
      locked={busy}
      size="sm"
      title={editing === 'new' ? t.documents.types.add : t.documents.types.rename}
      onSubmit={submit}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            {t.common.cancel}
          </Button>
          <Button type="submit" loading={busy} disabled={!valid}>
            {t.common.save}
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
            aria-invalid={(name !== '' && !valid) || undefined}
            onChange={(e) => setName(e.target.value)}
            placeholder={t.documents.types.placeholder}
            className="font-mono text-[13px]"
          />
        )}
      </Field>
    </Modal>
  )
}

function PreviewModal({ project, file, onClose }: { project: DocProject; file: DocFile | null; onClose: () => void }) {
  const [page, setPage] = useState(1)
  useEffect(() => setPage(1), [file])
  return (
    <Modal open={file !== null} onClose={onClose} size="lg" title={file?.filename ?? ''}>
      {file && (
        <PageView projectId={project.id} fileId={file.id} pageCount={file.pages.length} page={page} onPage={setPage} />
      )}
    </Modal>
  )
}
