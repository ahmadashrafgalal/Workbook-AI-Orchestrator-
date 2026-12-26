import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { Plus, ScanText, Shapes, TextSelect } from 'lucide-react'
import { useI18n } from '../../i18n'
import { useApi } from '../../lib/useApi'
import { api } from '../../lib/api'
import type { DocProject, ProjectKind } from '../../lib/documents'
import type { Model } from '../../lib/types'
import { cn, errorMessage, formatDate } from '../../lib/utils'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { EmptyState, ErrorState } from '../../components/ui/EmptyState'
import { Field, Input, Select, Textarea } from '../../components/ui/Field'
import { Modal } from '../../components/ui/Modal'
import { PageHeader } from '../../components/ui/PageHeader'
import { Skeleton } from '../../components/ui/Spinner'
import { Segmented } from '../../components/ui/Tabs'
import { useToast } from '../../components/ui/Toast'
import { IDENTIFIER } from './shared'

const KIND_ICON = { classification: Shapes, extraction: TextSelect }
type Filter = 'all' | ProjectKind

export function DocumentsPage() {
  const { t, locale } = useI18n()
  const navigate = useNavigate()
  const { data, loading, error, reload } = useApi<DocProject[]>('/api/documents/projects')
  const [params, setParams] = useSearchParams()
  const [creating, setCreating] = useState(params.get('new') === '1')
  const [query, setQuery] = useState('')
  // In the URL, so the sidebar can link straight to one kind.
  const kindParam = params.get('kind')
  const filter: Filter = kindParam === 'classification' || kindParam === 'extraction' ? kindParam : 'all'
  const setFilter = (next: Filter) => setParams(next === 'all' ? {} : { kind: next }, { replace: true })

  useEffect(() => {
    if (params.get('new') === '1') {
      setCreating(true)
      params.delete('new')
      setParams(params, { replace: true })
    }
  }, [params, setParams])

  const rows = useMemo(() => {
    const q = query.trim().toLowerCase()
    return (data ?? []).filter(
      (p) => (filter === 'all' || p.kind === filter) && (!q || `${p.name} ${p.slug}`.toLowerCase().includes(q)),
    )
  }, [data, query, filter])

  const newButton = (
    <Button icon={<Plus />} onClick={() => setCreating(true)}>
      {t.documents.new}
    </Button>
  )

  return (
    <div className="space-y-4">
      <PageHeader title={t.documents.title} description={t.documents.subtitle} actions={newButton} />
      {loading && !data ? (
        <Card className="divide-y divide-line">
          {[0, 1, 2].map((i) => (
            <div key={i} className="flex h-12 items-center gap-6 px-3.5">
              <Skeleton className="h-3.5 w-48" />
              <Skeleton className="ms-auto h-3.5 w-20" />
            </div>
          ))}
        </Card>
      ) : error ? (
        <ErrorState message={error} onRetry={reload} retryLabel={t.common.retry} />
      ) : !data?.length ? (
        <EmptyState
          icon={<ScanText />}
          title={t.documents.emptyTitle}
          description={t.documents.emptyDesc}
          action={newButton}
        />
      ) : (
        <>
          <div className="flex flex-wrap items-center gap-3">
            <Segmented<Filter>
              value={filter}
              onChange={setFilter}
              items={[
                { key: 'all', label: t.common.all },
                { key: 'classification', label: t.documents.kinds.classification },
                { key: 'extraction', label: t.documents.kinds.extraction },
              ]}
            />
            <Input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={t.documents.filterPlaceholder}
              aria-label={t.documents.filterPlaceholder}
              className="max-w-xs"
            />
          </div>
          <Card className="overflow-hidden">
            <div className="overflow-x-auto">
              <table className="wb-table">
                <thead>
                  <tr>
                    <th>{t.common.name}</th>
                    <th>{t.documents.colKind}</th>
                    <th className="max-md:hidden">{t.documents.readingModel}</th>
                    <th>{t.documents.colModel}</th>
                    <th className="text-end max-sm:hidden">{t.documents.colFiles}</th>
                    <th className="text-end max-lg:hidden">{t.common.created}</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((p) => (
                    <tr key={p.id} className="cursor-pointer" onClick={() => navigate(`/documents/${p.id}`)}>
                      <td className="w-full max-w-0 min-w-40 py-2.5">
                        <Link
                          to={`/documents/${p.id}`}
                          onClick={(e) => e.stopPropagation()}
                          className="block min-w-0 rounded-[4px] outline-none focus-visible:ring-[3px] focus-visible:ring-(--wb-ring)"
                        >
                          <span className="block truncate font-medium text-fg" dir="auto">
                            {p.name}
                          </span>
                          <span className="block truncate font-mono text-[12px] text-muted">
                            <bdi dir="ltr">{p.slug}</bdi>
                          </span>
                        </Link>
                      </td>
                      <td className="whitespace-nowrap">{t.documents.kinds[p.kind]}</td>
                      <td className="whitespace-nowrap max-md:hidden">
                        {p.reading_model_label ?? <span className="text-subtle">{t.documents.noReadingModel}</span>}
                      </td>
                      <td className="whitespace-nowrap">
                        {p.active_model ? (
                          <bdi dir="ltr">{p.active_model}</bdi>
                        ) : (
                          <span className="text-subtle">{t.documents.noModelInUse}</span>
                        )}
                        {p.review_count > 0 && (
                          <Badge tone="warning" className="ms-2">
                            {`${t.documents.tabs.review} ${p.review_count}`}
                          </Badge>
                        )}
                      </td>
                      <td className="text-end tabular-nums max-sm:hidden">{p.file_count}</td>
                      <td className="text-end whitespace-nowrap text-muted max-lg:hidden">
                        {formatDate(p.created_at, locale)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {rows.length === 0 && (
              <p className="px-6 py-10 text-center text-[13px] text-muted">{t.documents.noMatches}</p>
            )}
          </Card>
        </>
      )}
      <CreateModal open={creating} initialKind={filter === 'all' ? 'classification' : filter} onClose={() => setCreating(false)} />
    </div>
  )
}

function CreateModal({
  open,
  initialKind,
  onClose,
}: {
  open: boolean
  initialKind: ProjectKind
  onClose: () => void
}) {
  const { t } = useI18n()
  const toast = useToast()
  const navigate = useNavigate()
  const readers = useApi<Model[]>(open ? '/api/models?type=ocr' : null)
  const [kind, setKind] = useState<ProjectKind>(initialKind)
  const [name, setName] = useState('')
  const [slug, setSlug] = useState('')
  const [slugTouched, setSlugTouched] = useState(false)
  const [description, setDescription] = useState('')
  const [reader, setReader] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!open) return
    setKind(initialKind)
    setName('')
    setSlug('')
    setSlugTouched(false)
    setDescription('')
    setReader('')
    setBusy(false)
  }, [open, initialKind])

  const onName = (value: string) => {
    setName(value)
    if (!slugTouched) setSlug(value.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 64))
  }
  const slugOk = IDENTIFIER.test(slug)

  const submit = async () => {
    if (!name.trim() || !slugOk || busy) return
    setBusy(true)
    try {
      const project = await api.post<DocProject>('/api/documents/projects', {
        kind,
        name: name.trim(),
        slug,
        description: description.trim(),
        reading_model_id: reader || null,
      })
      toast.success(t.documents.created)
      navigate(`/documents/${project.id}`)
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
      title={t.documents.createTitle}
      onSubmit={submit}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            {t.common.cancel}
          </Button>
          <Button type="submit" loading={busy} disabled={!name.trim() || !slugOk}>
            {t.common.create}
          </Button>
        </>
      }
    >
      <div>
        <div className="mb-1.5 text-[12.5px] font-medium text-fg-2">{t.documents.kind}</div>
        <div role="radiogroup" aria-label={t.documents.kind} className="grid gap-2 sm:grid-cols-2">
          {(['classification', 'extraction'] as const).map((k) => {
            const Icon = KIND_ICON[k]
            return (
              <button
                key={k}
                type="button"
                role="radio"
                aria-checked={kind === k}
                onClick={() => setKind(k)}
                className={cn(
                  'flex items-start gap-3 rounded-[10px] border p-3 text-start transition-colors outline-none focus-visible:ring-[3px] focus-visible:ring-(--wb-ring)',
                  kind === k
                    ? 'border-brand-500 bg-accent-soft ring-1 ring-brand-500 ring-inset'
                    : 'border-line hover:border-line-strong hover:bg-surface-2',
                )}
              >
                <Icon className="mt-0.5 size-4 shrink-0 text-fg-2" />
                <span>
                  <span className="block text-[13.5px] font-medium text-fg">{t.documents.kinds[k]}</span>
                  <span className="block text-[12px] leading-snug text-muted">{t.documents.kindDesc[k]}</span>
                </span>
              </button>
            )
          })}
        </div>
      </div>
      <Field label={t.common.name}>
        {(id) => (
          <Input
            id={id}
            value={name}
            maxLength={200}
            onChange={(e) => onName(e.target.value)}
            placeholder={t.documents.namePlaceholder}
          />
        )}
      </Field>
      <Field label={t.documents.slug} hint={t.documents.slugHint}>
        {(id) => (
          <Input
            id={id}
            dir="ltr"
            value={slug}
            maxLength={64}
            spellCheck={false}
            aria-invalid={(slug !== '' && !slugOk) || undefined}
            onChange={(e) => {
              setSlug(e.target.value)
              setSlugTouched(true)
            }}
            placeholder="engineering-data"
            className="font-mono text-[13px]"
          />
        )}
      </Field>
      <Field label={t.common.description} optional={t.common.optional}>
        {(id) => <Textarea id={id} rows={2} value={description} onChange={(e) => setDescription(e.target.value)} />}
      </Field>
      <Field
        label={t.documents.readingModel}
        hint={t.documents.readingModelHint}
        error={readers.error ?? undefined}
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
    </Modal>
  )
}
