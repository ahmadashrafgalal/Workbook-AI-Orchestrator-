import { useEffect, useRef, useState, type DragEvent, type FormEvent, type ReactNode } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import {
  BrainCircuit,
  FileSearch,
  FileText,
  Layers,
  Library,
  Pencil,
  RefreshCw,
  RotateCcw,
  Scissors,
  Search,
  Trash2,
  Upload,
} from 'lucide-react'
import { useI18n } from '../i18n'
import { useAuth } from '../context/auth'
import { useApi } from '../lib/useApi'
import { api } from '../lib/api'
import type { Citation, DocumentStatus, KbDocument, KnowledgeBase, RetrievalMode, SearchOut } from '../lib/types'
import { cn, errorMessage, fmt, formatBytes, formatDate } from '../lib/utils'
import { Card, CardHeader } from '../components/ui/Card'
import { Button, ButtonLink, buttonClasses } from '../components/ui/Button'
import { Badge } from '../components/ui/Badge'
import { Skeleton, Spinner } from '../components/ui/Spinner'
import { EmptyState, ErrorState } from '../components/ui/EmptyState'
import { ConfirmDialog } from '../components/ui/ConfirmDialog'
import { Modal } from '../components/ui/Modal'
import { Field, Input, Textarea } from '../components/ui/Field'
import { useToast } from '../components/ui/Toast'
import { useCrumb } from '../components/layout/crumbs'

const ACCEPTED = ['.pdf', '.docx', '.txt', '.md', '.csv', '.json', '.html']
const MAX_BYTES = 50 * 1024 * 1024

const statusTone: Record<DocumentStatus, 'neutral' | 'info' | 'success' | 'danger'> = {
  queued: 'info',
  processing: 'info',
  ready: 'success',
  failed: 'danger',
}

export function KnowledgeDetailPage() {
  const { id = '' } = useParams()
  const { t, locale } = useI18n()
  const toast = useToast()
  const navigate = useNavigate()
  const { can } = useAuth()
  const canManage = can('knowledge:manage')
  const kb = useApi<KnowledgeBase>(`/api/knowledge/${id}`)
  const docs = useApi<KbDocument[]>(`/api/knowledge/${id}/documents`)
  const [editing, setEditing] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [reindexingAll, setReindexingAll] = useState(false)
  const [docToDelete, setDocToDelete] = useState<KbDocument | null>(null)
  useCrumb(kb.data?.name)

  const busyDocs = (docs.data ?? []).some((d) => d.status === 'queued' || d.status === 'processing')

  // Poll every 3s while anything is queued/processing; refresh KB counts when done.
  const reloadDocs = docs.reload
  const reloadKb = kb.reload
  const wasBusy = useRef(false)
  useEffect(() => {
    if (!busyDocs) {
      if (wasBusy.current) void reloadKb()
      wasBusy.current = false
      return
    }
    wasBusy.current = true
    const timer = window.setInterval(() => void reloadDocs(), 3000)
    return () => window.clearInterval(timer)
  }, [busyDocs, reloadDocs, reloadKb])

  if (kb.loading && !kb.data) {
    return (
      <div aria-busy="true">
        <Skeleton className="h-6 w-56" />
        <Skeleton className="mt-2.5 h-3.5 w-96 max-w-full" />
        <Skeleton className="mt-3 h-3 w-72 max-w-full" />
        <div className="mt-6 grid gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(320px,380px)]">
          <Skeleton className="h-64 rounded-[10px]" />
          <Skeleton className="h-64 rounded-[10px]" />
        </div>
      </div>
    )
  }
  if (kb.error && !kb.data) {
    return kb.errorStatus === 404 || kb.errorStatus === 422 ? (
      <EmptyState
        icon={<Library />}
        title={t.knowledge.notFound}
        action={
          <ButtonLink to="/knowledge" variant="secondary">
            {t.common.back}
          </ButtonLink>
        }
      />
    ) : (
      <ErrorState message={kb.error} onRetry={kb.reload} retryLabel={t.common.retry} />
    )
  }
  const base = kb.data
  if (!base) return null

  const removeKb = async () => {
    try {
      await api.del(`/api/knowledge/${base.id}`)
      toast.success(t.common.deleted)
      navigate('/knowledge', { replace: true })
    } catch (err) {
      toast.error(t.common.somethingWrong, errorMessage(err))
      throw err
    }
  }

  const removeDoc = async () => {
    if (!docToDelete) return
    try {
      await api.del(`/api/knowledge/${base.id}/documents/${docToDelete.id}`)
      docs.setData((list) => list?.filter((d) => d.id !== docToDelete.id))
      void kb.reload()
      toast.success(t.common.deleted)
    } catch (err) {
      toast.error(t.common.somethingWrong, errorMessage(err))
      throw err
    }
  }

  const reindexDoc = async (doc: KbDocument) => {
    try {
      const updated = await api.post<KbDocument>(`/api/knowledge/${base.id}/documents/${doc.id}/reindex`)
      docs.setData((list) => list?.map((d) => (d.id === updated.id ? updated : d)))
      toast.success(fmt(t.docs.reindexed, { name: doc.filename }))
    } catch (err) {
      toast.error(t.common.somethingWrong, errorMessage(err))
    }
  }

  const reindexAll = async () => {
    try {
      const { queued } = await api.post<{ queued: number }>(`/api/knowledge/${base.id}/reindex`)
      toast.success(fmt(t.docs.reindexedAll, { n: queued }))
      await docs.reload()
    } catch (err) {
      toast.error(t.common.somethingWrong, errorMessage(err))
      throw err
    }
  }

  const docList = [...(docs.data ?? [])].sort((a, b) => b.created_at.localeCompare(a.created_at))

  return (
    <div>
      <div className="mb-6 flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
        <div className="min-w-0 flex-1">
          <h1 className="truncate text-[20px] leading-7 font-semibold text-fg" dir="auto">
            {base.name}
          </h1>
          {base.description && (
            <p className="mt-1 max-w-2xl text-[13.5px] text-muted" dir="auto">
              {base.description}
            </p>
          )}
          <div className="mt-2.5 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-[12.5px] text-muted">
            <MetaItem icon={<BrainCircuit />} title={t.knowledge.embeddingModel}>
              <span className="text-fg-2">{base.embedding_model_label ?? '—'}</span>
              {base.embedding_dimensions != null && (
                <span className="ms-1.5 tabular-nums">· {fmt(t.knowledge.dimensions, { n: base.embedding_dimensions })}</span>
              )}
            </MetaItem>
            <MetaItem icon={<Scissors />} title={t.knowledge.chunkSize}>
              <span className="tabular-nums">
                {fmt(t.knowledge.chunking, { size: base.chunk_size, overlap: base.chunk_overlap })}
              </span>
            </MetaItem>
            <MetaItem icon={<FileText />}>
              <span className="tabular-nums">{fmt(t.knowledge.documents, { n: base.document_count })}</span>
            </MetaItem>
            <MetaItem icon={<Layers />}>
              <span className="tabular-nums">{fmt(t.knowledge.chunks, { n: base.chunk_count })}</span>
            </MetaItem>
          </div>
        </div>
        {canManage && (
          <div className="flex items-center gap-2">
            <Button variant="secondary" icon={<Pencil />} onClick={() => setEditing(true)}>
              {t.common.edit}
            </Button>
            <Button
              variant="ghost"
              size="icon"
              icon={<Trash2 />}
              onClick={() => setDeleting(true)}
              aria-label={t.common.delete}
              title={t.common.delete}
              className="hover:text-red-600 dark:hover:text-red-400"
            />
          </div>
        )}
      </div>

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(320px,380px)]">
        <div className="min-w-0 space-y-4">
          {canManage && (
            <UploadZone
              kbId={base.id}
              onUploaded={(created) => {
                docs.setData((list) => [...created, ...(list ?? [])])
                void kb.reload()
              }}
            />
          )}

          <Card className="overflow-hidden">
            <CardHeader
              title={
                <span className="inline-flex items-center gap-2">
                  {t.docs.title}
                  {docs.data && <span className="text-[12.5px] font-normal text-muted tabular-nums">{docList.length}</span>}
                </span>
              }
              actions={
                <span className="flex items-center gap-1">
                {canManage && docList.length > 0 && (
                  <Button variant="ghost" size="sm" onClick={() => setReindexingAll(true)}>
                    {t.docs.reindexAll}
                  </Button>
                )}
                <Button
                  variant="ghost"
                  size="icon-sm"
                  onClick={() => void docs.reload()}
                  aria-label={t.common.retry}
                  title={t.common.retry}
                >
                  <RefreshCw className={cn(docs.loading && 'animate-spin')} />
                </Button>
                </span>
              }
            />
            {busyDocs && (
              <div className="flex items-center gap-2 border-t border-line bg-surface-2/50 px-5 py-2 text-[12.5px] text-muted">
                <Spinner className="size-3.5 text-sky-500" />
                {t.docs.processingNote}
              </div>
            )}
            {docs.loading && !docs.data ? (
              <div className="divide-y divide-line border-t border-line">
                {[0, 1, 2].map((i) => (
                  <div key={i} className="flex h-12 items-center gap-3 px-3.5">
                    <Skeleton className="h-6 w-8 rounded-[5px]" />
                    <Skeleton className="h-3.5 w-48" />
                    <Skeleton className="ms-auto h-3.5 w-16" />
                  </div>
                ))}
              </div>
            ) : docList.length === 0 ? (
              <div className="border-t border-line">
                <EmptyState compact icon={<FileText />} title={t.docs.empty} description={t.docs.emptyDesc} />
              </div>
            ) : (
              <div className="overflow-x-auto border-t border-line">
                <table className="wb-table">
                  <thead>
                    <tr>
                      <th>{t.docs.file}</th>
                      <th className="text-end max-sm:hidden">{t.docs.size}</th>
                      <th>{t.docs.status}</th>
                      <th className="text-end">{t.docs.chunks}</th>
                      <th className="text-end max-md:hidden">{t.docs.added}</th>
                      {canManage && (
                        <th className="w-0">
                          <span className="sr-only">{t.common.actions}</span>
                        </th>
                      )}
                    </tr>
                  </thead>
                  <tbody>
                    {docList.map((d) => (
                      <tr key={d.id} className="group">
                        <td className="w-full max-w-0">
                          <div className="flex items-center gap-2.5">
                            <FileBadge filename={d.filename} />
                            <div className="min-w-0">
                              <p className="truncate font-medium text-fg" title={d.filename} dir="auto">
                                {d.filename}
                              </p>
                              {d.status === 'failed' && d.error && (
                                <p className="truncate text-[12px] text-red-600 dark:text-red-400" title={d.error} dir="auto">
                                  {d.error}
                                </p>
                              )}
                            </div>
                          </div>
                        </td>
                        <td className="text-end whitespace-nowrap text-muted tabular-nums max-sm:hidden">
                          {formatBytes(d.size_bytes)}
                        </td>
                        <td className="whitespace-nowrap">
                          <Badge
                            tone={statusTone[d.status]}
                            dot
                            title={d.status === 'failed' ? (d.error ?? undefined) : undefined}
                            className={cn(
                              (d.status === 'processing' || d.status === 'queued') && '[&>.dot]:animate-pulse',
                              d.status === 'failed' && 'cursor-help',
                            )}
                          >
                            {t.docs.statuses[d.status]}
                          </Badge>
                        </td>
                        <td className="text-end text-fg-2 tabular-nums">
                          {d.status === 'ready' ? d.chunk_count : <span className="text-subtle">—</span>}
                        </td>
                        <td className="text-end whitespace-nowrap text-muted max-md:hidden">{formatDate(d.created_at, locale)}</td>
                        {canManage && (
                          <td className="ps-0 whitespace-nowrap">
                            <div className="flex items-center justify-end gap-0.5">
                              {(d.status === 'failed' || d.status === 'ready') && (
                                <Button
                                  variant="ghost"
                                  size="icon-sm"
                                  onClick={() => void reindexDoc(d)}
                                  aria-label={t.docs.reindex}
                                  title={t.docs.reindex}
                                >
                                  <RotateCcw />
                                </Button>
                              )}
                              <Button
                                variant="ghost"
                                size="icon-sm"
                                onClick={() => setDocToDelete(d)}
                                aria-label={t.common.delete}
                                title={t.common.delete}
                                className="hover:text-red-600 dark:hover:text-red-400"
                              >
                                <Trash2 />
                              </Button>
                            </div>
                          </td>
                        )}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </div>

        <RetrievalPanel kbId={base.id} />
      </div>

      <EditKnowledgeModal open={editing && canManage} kb={base} onClose={() => setEditing(false)} onSaved={(k) => kb.setData(k)} />

      <ConfirmDialog
        open={deleting}
        onClose={() => setDeleting(false)}
        onConfirm={removeKb}
        title={t.knowledge.deleteTitle}
        description={fmt(t.knowledge.deleteDesc, { name: base.name })}
        confirmText={base.name}
      />
      <ConfirmDialog
        open={reindexingAll}
        onClose={() => setReindexingAll(false)}
        onConfirm={reindexAll}
        title={t.docs.reindexAllTitle}
        description={t.docs.reindexAllDesc}
        confirmLabel={t.docs.reindexAll}
        tone="primary"
      />
      <ConfirmDialog
        open={docToDelete !== null}
        onClose={() => setDocToDelete(null)}
        onConfirm={removeDoc}
        title={t.docs.deleteTitle}
        description={docToDelete ? fmt(t.docs.deleteDesc, { name: docToDelete.filename }) : undefined}
      />
    </div>
  )
}

function MetaItem({ icon, title, children }: { icon: ReactNode; title?: string; children: ReactNode }) {
  return (
    <span className="inline-flex min-w-0 items-center gap-1.5" title={title}>
      <span className="text-subtle [&_svg]:size-3.5">{icon}</span>
      {children}
    </span>
  )
}

/** Neutral monogram for the file type (PDF, DOCX, …). */
function FileBadge({ filename }: { filename: string }) {
  const ext = filename.includes('.') ? (filename.split('.').pop()?.toLowerCase() ?? '') : ''
  return (
    <span
      className="inline-flex h-6 w-9 shrink-0 items-center justify-center rounded-[5px] border border-line bg-surface-2 font-mono text-[9.5px] font-semibold tracking-wide text-muted uppercase"
      aria-hidden="true"
    >
      {ext.slice(0, 4) || 'file'}
    </span>
  )
}

function UploadZone({ kbId, onUploaded }: { kbId: string; onUploaded: (docs: KbDocument[]) => void }) {
  const { t } = useI18n()
  const toast = useToast()
  const inputRef = useRef<HTMLInputElement>(null)
  const [dragging, setDragging] = useState(false)
  const [uploading, setUploading] = useState(0)
  const dragDepth = useRef(0)

  const handleFiles = async (fileList: FileList | File[]) => {
    const files = Array.from(fileList)
    const accepted: File[] = []
    for (const f of files) {
      const ext = '.' + (f.name.split('.').pop()?.toLowerCase() ?? '')
      if (!ACCEPTED.includes(ext) || f.size > MAX_BYTES) {
        toast.error(fmt(t.docs.rejected, { name: f.name }))
      } else {
        accepted.push(f)
      }
    }
    if (accepted.length === 0) return
    const form = new FormData()
    accepted.forEach((f) => form.append('files', f, f.name))
    setUploading(accepted.length)
    try {
      const created = await api.upload<KbDocument[]>(`/api/knowledge/${kbId}/documents`, form)
      toast.success(fmt(t.docs.uploaded, { n: created.length }))
      onUploaded(created)
    } catch (err) {
      toast.error(t.common.somethingWrong, errorMessage(err))
    } finally {
      setUploading(0)
      if (inputRef.current) inputRef.current.value = ''
    }
  }

  const onDrop = (e: DragEvent) => {
    e.preventDefault()
    dragDepth.current = 0
    setDragging(false)
    if (uploading) return
    if (e.dataTransfer.files.length) void handleFiles(e.dataTransfer.files)
  }

  return (
    <div
      onDragEnter={(e) => {
        e.preventDefault()
        dragDepth.current += 1
        setDragging(true)
      }}
      onDragOver={(e) => e.preventDefault()}
      onDragLeave={() => {
        dragDepth.current -= 1
        if (dragDepth.current <= 0) setDragging(false)
      }}
      onDrop={onDrop}
      className={cn(
        'relative rounded-[10px] border border-dashed transition-colors duration-150',
        dragging ? 'border-brand-500 bg-accent-soft' : 'border-line-strong bg-surface hover:bg-accent-soft/50',
      )}
    >
      <button
        type="button"
        disabled={uploading > 0}
        onClick={() => inputRef.current?.click()}
        className="group flex w-full items-center gap-4 rounded-[10px] px-5 py-4 text-start outline-none focus-visible:ring-[3px] focus-visible:ring-(--wb-ring) disabled:cursor-progress"
      >
        <span
          className={cn(
            'flex size-9 shrink-0 items-center justify-center rounded-[8px] border bg-surface transition-colors [&_svg]:size-4',
            dragging ? 'border-brand-500/40 text-accent-fg' : 'border-line text-muted group-hover:text-fg-2',
          )}
        >
          {uploading ? <Spinner className="size-4" /> : <Upload />}
        </span>
        <span className="min-w-0 flex-1">
          <span className="block text-[13.5px] font-medium text-fg">
            {uploading ? fmt(t.docs.uploading, { n: uploading }) : t.docs.uploadTitle}
          </span>
          <span className="block truncate text-[12.5px] text-muted">{t.docs.uploadDesc}</span>
        </span>
        {!uploading && (
          <span className={buttonClasses('secondary', 'sm', 'pointer-events-none max-sm:hidden')}>{t.knowledge.browse}</span>
        )}
      </button>
      <input
        ref={inputRef}
        type="file"
        multiple
        accept={ACCEPTED.join(',')}
        className="hidden"
        onChange={(e) => e.target.files && void handleFiles(e.target.files)}
      />
    </div>
  )
}

function RetrievalPanel({ kbId }: { kbId: string }) {
  const { t } = useI18n()
  const [query, setQuery] = useState('')
  const [topK, setTopK] = useState(5)
  const [mode, setMode] = useState<RetrievalMode>('hybrid')
  const [results, setResults] = useState<Citation[] | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const run = async (e: FormEvent) => {
    e.preventDefault()
    if (!query.trim()) return
    setBusy(true)
    setError(null)
    try {
      const res = await api.post<SearchOut>(`/api/knowledge/${kbId}/search`, { query: query.trim(), top_k: topK, mode })
      setResults(res.results) // already in final rank order (fusion / rerank)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  const maxScore = Math.max(...(results ?? []).map((r) => r.score), 0)
  // Cosine-style scores (0–1) are shown on an absolute scale; anything else relative to the best hit.
  const barWidth = (score: number) => {
    const ratio = maxScore <= 1 ? score : maxScore > 0 ? score / maxScore : 0
    return `${Math.max(3, Math.min(100, ratio * 100))}%`
  }

  return (
    <Card className="h-fit overflow-hidden xl:sticky xl:top-16">
      <CardHeader icon={<FileSearch />} title={t.retrieval.title} description={t.retrieval.desc} />
      <form onSubmit={run} className="px-4 pb-4">
        <div className="rounded-[8px] border border-line-strong/80 bg-surface transition-[border-color,box-shadow] duration-150 focus-within:border-brand-500 focus-within:ring-[3px] focus-within:ring-(--wb-ring) hover:border-line-strong dark:border-line-strong dark:bg-surface-2/40">
          <textarea
            dir="auto"
            rows={3}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault()
                e.currentTarget.form?.requestSubmit()
              }
            }}
            placeholder={t.retrieval.placeholder}
            aria-label={t.retrieval.placeholder}
            className="block w-full resize-none bg-transparent px-3 pt-2.5 pb-1 text-[13.5px] leading-relaxed text-fg outline-none placeholder:text-subtle"
          />
          <div className="flex items-center gap-2 px-2 pb-2">
            <label className="flex items-center gap-1.5 ps-1 text-[12px] whitespace-nowrap text-muted">
              {t.retrieval.topK}
              <input
                type="number"
                min={1}
                max={20}
                value={topK}
                onChange={(e) => setTopK(Math.max(1, Math.min(20, Number(e.target.value) || 1)))}
                className="h-6 w-12 rounded-[6px] border border-line bg-surface-2 px-1.5 text-center text-[12px] text-fg tabular-nums outline-none focus:border-brand-500"
              />
            </label>
            <select
              value={mode}
              onChange={(e) => setMode(e.target.value as RetrievalMode)}
              aria-label={t.retrieval.mode}
              title={t.retrieval.mode}
              className="h-6 shrink-0 rounded-[6px] border border-line bg-surface-2 px-1.5 text-[12px] text-fg outline-none focus:border-brand-500"
            >
              {(['hybrid', 'semantic', 'keyword'] as const).map((m) => (
                <option key={m} value={m}>
                  {t.retrieval.modes[m]}
                </option>
              ))}
            </select>
            <Button
              type="submit"
              size="icon-sm"
              loading={busy}
              disabled={!query.trim()}
              icon={<Search />}
              aria-label={t.retrieval.run}
              title={t.retrieval.run}
              className="ms-auto"
            />
          </div>
        </div>
      </form>
      <div className="max-h-[560px] overflow-y-auto border-t border-line">
        {error ? (
          <p className="px-4 py-6 text-[13px] text-red-600 dark:text-red-400" dir="auto">
            {error}
          </p>
        ) : results === null ? (
          <p className="px-4 py-10 text-center text-[12.5px] text-muted">{t.retrieval.empty}</p>
        ) : results.length === 0 ? (
          <p className="px-4 py-10 text-center text-[12.5px] text-muted">{t.retrieval.noResults}</p>
        ) : (
          <ol className="divide-y divide-line">
            {results.map((r, i) => (
              <li key={`${r.document_id}-${r.chunk_index}-${i}`} className="px-4 py-3 transition-colors hover:bg-surface-2/50">
                <div className="flex items-center gap-2.5">
                  <span className="w-5 shrink-0 font-mono text-[11px] text-subtle tabular-nums">
                    {String(i + 1).padStart(2, '0')}
                  </span>
                  <span className="min-w-0 flex-1 truncate text-[12.5px] font-medium text-fg" title={r.filename} dir="auto">
                    {r.filename}
                    <span className="ms-1.5 font-mono text-[11px] font-normal text-subtle">#{r.chunk_index + 1}</span>
                  </span>
                  <span className="flex shrink-0 items-center gap-2" title={`${t.retrieval.score}: ${r.score.toFixed(3)}`}>
                    <span className="h-1 w-12 overflow-hidden rounded-full bg-surface-3">
                      <span className="block h-full rounded-full bg-brand-500" style={{ width: barWidth(r.score) }} />
                    </span>
                    <span className="w-10 text-end font-mono text-[11.5px] text-fg-2 tabular-nums" dir="ltr">
                      {r.score.toFixed(3)}
                    </span>
                  </span>
                </div>
                {(r.section || (r.matched_by && r.matched_by.length > 0)) && (
                  <div className="mt-1 flex flex-wrap items-center gap-1.5 ps-7.5">
                    {r.section && (
                      <span className="min-w-0 truncate text-[11.5px] text-muted" dir="auto" title={r.section}>
                        {r.section}
                      </span>
                    )}
                    {r.matched_by?.map((m) => (
                      <span
                        key={m}
                        className="rounded-[4px] bg-surface-2 px-1.5 py-px text-[10.5px] font-medium text-fg-2"
                        title={t.retrieval.matchedBy}
                      >
                        {t.retrieval.sources[m]}
                      </span>
                    ))}
                  </div>
                )}
                <p className="mt-1.5 line-clamp-5 ps-7.5 text-[12.5px] leading-relaxed whitespace-pre-wrap text-fg-2" dir="auto">
                  {r.snippet ?? r.content}
                </p>
              </li>
            ))}
          </ol>
        )}
      </div>
    </Card>
  )
}

function EditKnowledgeModal({
  open,
  kb,
  onClose,
  onSaved,
}: {
  open: boolean
  kb: KnowledgeBase
  onClose: () => void
  onSaved: (kb: KnowledgeBase) => void
}) {
  const { t } = useI18n()
  const toast = useToast()
  const [name, setName] = useState(kb.name)
  const [description, setDescription] = useState(kb.description)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (open) {
      setName(kb.name)
      setDescription(kb.description)
      setBusy(false)
    }
  }, [open, kb])

  const submit = async () => {
    if (!name.trim() || busy) return
    setBusy(true)
    try {
      const updated = await api.patch<KnowledgeBase>(`/api/knowledge/${kb.id}`, {
        name: name.trim(),
        description: description.trim(),
      })
      onSaved(updated)
      toast.success(t.common.saved)
      onClose()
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
      title={t.knowledge.editTitle}
      onSubmit={submit}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            {t.common.cancel}
          </Button>
          <Button type="submit" loading={busy} disabled={!name.trim()}>
            {t.common.save}
          </Button>
        </>
      }
    >
      <Field label={t.common.name}>
        {(id) => <Input id={id} value={name} maxLength={120} onChange={(e) => setName(e.target.value)} />}
      </Field>
      <Field label={t.common.description} optional={t.common.optional}>
        {(id) => <Textarea id={id} rows={3} value={description} onChange={(e) => setDescription(e.target.value)} />}
      </Field>
    </Modal>
  )
}
