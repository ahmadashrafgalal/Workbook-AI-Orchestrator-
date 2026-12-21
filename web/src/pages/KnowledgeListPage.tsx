import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { ChevronDown, Library, Plus, Search } from 'lucide-react'
import { useI18n } from '../i18n'
import { useAuth } from '../context/auth'
import { useApi } from '../lib/useApi'
import { api } from '../lib/api'
import type { KnowledgeBase, Model } from '../lib/types'
import { cn, errorMessage, fmt, formatDate } from '../lib/utils'
import { PageHeader } from '../components/ui/PageHeader'
import { Button } from '../components/ui/Button'
import { Card } from '../components/ui/Card'
import { Skeleton } from '../components/ui/Spinner'
import { EmptyState, ErrorState } from '../components/ui/EmptyState'
import { Modal } from '../components/ui/Modal'
import { Field, Input, Select, Textarea } from '../components/ui/Field'
import { useToast } from '../components/ui/Toast'

export function KnowledgeListPage() {
  const { t, locale } = useI18n()
  const { can } = useAuth()
  const navigate = useNavigate()
  const canManage = can('knowledge:manage')
  const { data, loading, error, reload } = useApi<KnowledgeBase[]>('/api/knowledge')
  const [params, setParams] = useSearchParams()
  const [creating, setCreating] = useState(params.get('new') === '1' && canManage)
  const [query, setQuery] = useState('')

  useEffect(() => {
    if (params.get('new') === '1') {
      setCreating(canManage)
      params.delete('new')
      setParams(params, { replace: true })
    }
  }, [params, setParams, canManage])

  const q = query.trim().toLowerCase()
  const all = useMemo(() => data ?? [], [data])
  const rows = useMemo(() => {
    const list = q
      ? all.filter(
          (kb) =>
            kb.name.toLowerCase().includes(q) ||
            kb.description.toLowerCase().includes(q) ||
            (kb.embedding_model_label ?? '').toLowerCase().includes(q),
        )
      : all
    return [...list].sort((a, b) => b.created_at.localeCompare(a.created_at))
  }, [all, q])

  return (
    <div className="space-y-4">
      <PageHeader
        title={t.knowledge.title}
        description={t.knowledge.subtitle}
        actions={
          canManage ? (
            <Button icon={<Plus />} onClick={() => setCreating(true)}>
              {t.knowledge.new}
            </Button>
          ) : undefined
        }
      />

      {loading && !data ? (
        <TableSkeleton />
      ) : error ? (
        <ErrorState message={error} onRetry={reload} retryLabel={t.common.retry} />
      ) : all.length === 0 ? (
        <EmptyState
          icon={<Library />}
          title={t.knowledge.emptyTitle}
          description={t.knowledge.emptyDesc}
          action={
            canManage ? (
              <Button icon={<Plus />} onClick={() => setCreating(true)}>
                {t.knowledge.new}
              </Button>
            ) : undefined
          }
        />
      ) : (
        <>
          <div className="flex flex-wrap items-center gap-3">
            <div className="relative w-full max-w-xs">
              <Search className="pointer-events-none absolute start-2.5 top-1/2 size-3.5 -translate-y-1/2 text-subtle" />
              <Input
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Escape' && query) {
                    e.stopPropagation()
                    setQuery('')
                  }
                }}
                placeholder={t.knowledge.filterPlaceholder}
                aria-label={t.knowledge.filterPlaceholder}
                className="ps-8"
              />
            </div>
            <span className="ms-auto text-[12.5px] text-muted tabular-nums">
              {q ? `${rows.length} / ${all.length}` : all.length}
            </span>
          </div>

          <Card className="overflow-hidden">
            <div className="overflow-x-auto">
              <table className="wb-table">
                <thead>
                  <tr>
                    <th>{t.knowledge.colName}</th>
                    <th className="max-md:hidden">{t.knowledge.embeddingModel}</th>
                    <th className="text-end">{t.knowledge.colDocuments}</th>
                    <th className="text-end max-sm:hidden">{t.knowledge.colChunks}</th>
                    <th className="text-end max-sm:hidden">{t.knowledge.colCreated}</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((kb) => (
                    <tr key={kb.id} className="cursor-pointer" onClick={() => navigate(`/knowledge/${kb.id}`)}>
                      <td className="w-full max-w-0 py-2.5">
                        <Link
                          to={`/knowledge/${kb.id}`}
                          onClick={(e) => e.stopPropagation()}
                          className="block min-w-0 rounded-[4px] outline-none focus-visible:ring-[3px] focus-visible:ring-(--wb-ring)"
                        >
                          <span className="block truncate font-medium text-fg" dir="auto">
                            {kb.name}
                          </span>
                          {kb.description && (
                            <span className="block truncate text-[12.5px] text-muted" dir="auto">
                              {kb.description}
                            </span>
                          )}
                        </Link>
                      </td>
                      <td className="whitespace-nowrap text-fg-2 max-md:hidden">
                        {kb.embedding_model_label ?? <span className="text-subtle">—</span>}
                      </td>
                      <td className="text-end text-fg-2 tabular-nums">{kb.document_count}</td>
                      <td className="text-end text-fg-2 tabular-nums max-sm:hidden">{kb.chunk_count}</td>
                      <td className="text-end whitespace-nowrap text-muted max-sm:hidden">{formatDate(kb.created_at, locale)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {rows.length === 0 && (
                <div className="flex flex-col items-center gap-2 border-t border-line px-6 py-10 text-center">
                  <p className="text-[13px] text-muted">{fmt(t.knowledge.noMatches, { q: query.trim() })}</p>
                  <Button variant="secondary" size="sm" onClick={() => setQuery('')}>
                    {t.knowledge.clearFilter}
                  </Button>
                </div>
              )}
            </div>
          </Card>
        </>
      )}

      {canManage && <CreateKnowledgeModal open={creating} onClose={() => setCreating(false)} />}
    </div>
  )
}

function TableSkeleton() {
  return (
    <Card className="overflow-hidden">
      <div className="h-9 border-b border-line" />
      <div className="divide-y divide-line">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className="flex h-12 items-center gap-6 px-3.5">
            <Skeleton className="h-3.5 w-48" />
            <Skeleton className="h-3.5 w-28 max-md:hidden" />
            <Skeleton className="ms-auto h-3.5 w-10" />
            <Skeleton className="h-3.5 w-16 max-sm:hidden" />
          </div>
        ))}
      </div>
    </Card>
  )
}

function CreateKnowledgeModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { t } = useI18n()
  const toast = useToast()
  const navigate = useNavigate()
  const models = useApi<Model[]>(open ? '/api/models?type=embedding' : null)
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [modelId, setModelId] = useState('')
  const [advanced, setAdvanced] = useState(false)
  const [chunkSize, setChunkSize] = useState(1000)
  const [chunkOverlap, setChunkOverlap] = useState(150)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (open) {
      setName('')
      setDescription('')
      setModelId('')
      setAdvanced(false)
      setChunkSize(1000)
      setChunkOverlap(150)
      setBusy(false)
    }
  }, [open])

  // Preselect the only/first embedding model.
  useEffect(() => {
    const first = models.data?.[0]
    if (first && !modelId) setModelId(first.id)
  }, [models.data, modelId])

  // Server limits: chunk_size 200–8000, chunk_overlap 0–2000 (and at most half the chunk size).
  const overlapInvalid = chunkOverlap > Math.floor(chunkSize / 2) || chunkOverlap > 2000
  const sizeInvalid = chunkSize < 200 || chunkSize > 8000
  const canSubmit = name.trim() && modelId && !sizeInvalid && chunkOverlap >= 0 && !overlapInvalid

  const submit = async () => {
    if (!canSubmit || busy) return
    setBusy(true)
    try {
      const kb = await api.post<KnowledgeBase>('/api/knowledge', {
        name: name.trim(),
        description: description.trim(),
        embedding_model_id: modelId,
        chunk_size: chunkSize,
        chunk_overlap: chunkOverlap,
      })
      toast.success(t.knowledge.created)
      onClose()
      navigate(`/knowledge/${kb.id}`)
    } catch (err) {
      toast.error(t.common.somethingWrong, errorMessage(err))
      setBusy(false)
    }
  }

  const embeddingModels = models.data ?? []

  return (
    <Modal
      open={open}
      onClose={onClose}
      locked={busy}
      title={t.knowledge.createTitle}
      description={t.knowledge.createDesc}
      onSubmit={submit}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            {t.common.cancel}
          </Button>
          <Button type="submit" loading={busy} disabled={!canSubmit}>
            {t.common.create}
          </Button>
        </>
      }
    >
      <Field label={t.common.name}>
        {(id) => (
          <Input id={id} value={name} maxLength={120} onChange={(e) => setName(e.target.value)} placeholder={t.knowledge.namePlaceholder} />
        )}
      </Field>
      <Field label={t.common.description} optional={t.common.optional}>
        {(id) => (
          <Textarea
            id={id}
            rows={2}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder={t.knowledge.descPlaceholder}
          />
        )}
      </Field>
      <Field label={t.knowledge.embeddingModel}>
        {(id) =>
          models.loading && !models.data ? (
            <Skeleton className="h-8 w-full" />
          ) : embeddingModels.length === 0 ? (
            <div className="rounded-[8px] border border-line bg-surface-2/60 px-3 py-2.5 text-[13px] text-fg-2">
              {t.knowledge.noEmbeddingModels}{' '}
              <Link to="/models" onClick={onClose} className="font-medium text-accent-fg hover:underline">
                {t.knowledge.addEmbeddingLink}
              </Link>
            </div>
          ) : (
            <Select id={id} value={modelId} onChange={(e) => setModelId(e.target.value)}>
              <option value="" disabled>
                {t.knowledge.selectEmbedding}
              </option>
              {embeddingModels.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.label || m.name} — {m.provider_name}
                </option>
              ))}
            </Select>
          )
        }
      </Field>

      <div className="rounded-[8px] border border-line">
        <button
          type="button"
          onClick={() => setAdvanced((a) => !a)}
          aria-expanded={advanced}
          className="flex h-9 w-full items-center justify-between rounded-[8px] px-3 text-[13px] font-medium text-fg-2 outline-none hover:text-fg focus-visible:ring-[3px] focus-visible:ring-(--wb-ring)"
        >
          {t.knowledge.advanced}
          <ChevronDown className={cn('size-4 text-muted transition-transform', advanced && 'rotate-180')} />
        </button>
        {advanced && (
          <div className="grid gap-4 border-t border-line p-3 sm:grid-cols-2">
            <Field label={t.knowledge.chunkSize} hint={t.knowledge.chunkSizeHint}>
              {(id) => (
                <Input
                  id={id}
                  type="number"
                  min={200}
                  max={8000}
                  step={50}
                  value={chunkSize}
                  onChange={(e) => setChunkSize(Number(e.target.value))}
                />
              )}
            </Field>
            <Field
              label={t.knowledge.chunkOverlap}
              hint={t.knowledge.chunkOverlapHint}
              error={overlapInvalid ? `≤ ${Math.min(2000, Math.floor(chunkSize / 2))}` : null}
            >
              {(id) => (
                <Input
                  id={id}
                  type="number"
                  min={0}
                  max={2000}
                  step={10}
                  value={chunkOverlap}
                  aria-invalid={overlapInvalid || undefined}
                  onChange={(e) => setChunkOverlap(Number(e.target.value))}
                />
              )}
            </Field>
          </div>
        )}
      </div>
    </Modal>
  )
}
