import { useEffect, useRef, useState, type DragEvent, type ReactNode } from 'react'
import { ImageOff, Info, Minus, Plus, ScanText, Upload } from 'lucide-react'
import { useI18n } from '../../i18n'
import { api } from '../../lib/api'
import { usePageImage, type DocFile, type DocProject, type RunStatus, type Warning } from '../../lib/documents'
import { cn, errorMessage, fmt } from '../../lib/utils'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { Spinner } from '../../components/ui/Spinner'
import { useToast } from '../../components/ui/Toast'

export const base = (project: { id: string }) => `/api/documents/projects/${project.id}`
export const IDENTIFIER = /^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/
const ACCEPT = '.pdf,.png,.jpg,.jpeg,.tif,.tiff'

/** Calls `reload` every few seconds while `active` (queued jobs have no push channel). */
export function usePolling(active: boolean, reload: () => unknown, ms = 2500) {
  const latest = useRef(reload)
  latest.current = reload
  useEffect(() => {
    if (!active) return
    const timer = window.setInterval(() => void latest.current(), ms)
    return () => window.clearInterval(timer)
  }, [active, ms])
}

export function NotLinkedBanner({ project, onLink }: { project: DocProject; onLink: () => void }) {
  const { t } = useI18n()
  if (project.reading_model_id) return null
  return (
    <div className="mb-5 flex flex-wrap items-center gap-3 rounded-[10px] border border-amber-200 bg-amber-50 px-4 py-3 dark:border-amber-500/25 dark:bg-amber-500/10">
      <ScanText className="size-4 shrink-0 text-amber-700 dark:text-amber-300" />
      <div className="min-w-0 flex-1 text-[13px] text-amber-900 dark:text-amber-100">
        <p className="font-medium">{t.documents.notLinked.title}</p>
        <p className="opacity-85">{t.documents.notLinked.desc}</p>
      </div>
      <Button variant="secondary" size="sm" onClick={onLink}>
        {t.documents.notLinked.action}
      </Button>
    </div>
  )
}

export function Note({ children }: { children: ReactNode }) {
  return (
    <p className="flex items-start gap-2 text-[12.5px] leading-relaxed text-muted">
      <Info className="mt-0.5 size-3.5 shrink-0" />
      <span>{children}</span>
    </p>
  )
}

const TONES: Record<RunStatus, 'info' | 'success' | 'danger' | 'warning'> = {
  queued: 'info',
  running: 'info',
  succeeded: 'success',
  rejected: 'danger',
  needs_review: 'warning',
  failed: 'danger',
}

export function RunBadge({ status }: { status: RunStatus }) {
  const { t } = useI18n()
  return (
    <Badge tone={TONES[status]} dot>
      {t.documents.test.statuses[status]}
    </Badge>
  )
}

export function useReason() {
  const { t } = useI18n()
  return (reason: string | null) =>
    reason ? ((t.documents.reasons as Record<string, string>)[reason] ?? reason) : null
}

export function useWarning() {
  const { t } = useI18n()
  return (w: Warning) =>
    fmt((t.documents.warnings as Record<string, string>)[w.code] ?? w.code, {
      field: w.field ?? '',
      page: w.page ?? '',
      message: w.message ?? '',
    })
}

export function percent(value: number | null | undefined): string | null {
  // Rounded down, so 99.96% never reads as certain.
  return value == null ? null : `${(Math.floor(value * 1000) / 10).toFixed(1)}%`
}

/** Uploads one file per request, so a single bad file does not block the rest. */
export function UploadZone({
  project,
  typeId,
  typeName,
  onUploaded,
  compact,
}: {
  project: DocProject
  typeId?: string | null
  typeName?: string
  onUploaded: (files: DocFile[]) => void
  compact?: boolean
}) {
  const { t } = useI18n()
  const toast = useToast()
  const [progress, setProgress] = useState<{ done: number; total: number } | null>(null)

  const upload = async (files: File[]) => {
    const created: DocFile[] = []
    const failed: string[] = []
    setProgress({ done: 0, total: files.length })
    for (const [i, file] of files.entries()) {
      const form = new FormData()
      form.append('files', file)
      if (typeId) form.append('doc_type_id', typeId)
      try {
        created.push(...(await api.upload<DocFile[]>(`${base(project)}/files`, form)))
      } catch (err) {
        failed.push(errorMessage(err))
      }
      setProgress({ done: i + 1, total: files.length })
    }
    setProgress(null)
    if (created.length) {
      toast.success(fmt(t.documents.upload.done, { n: created.length }))
      onUploaded(created)
    }
    if (failed.length) toast.error(fmt(t.documents.upload.failed, { n: failed.length }), failed.slice(0, 4).join(' · '))
  }

  return (
    <DropZone
      compact={compact}
      busy={progress ? fmt(t.documents.upload.busy, progress) : null}
      hint={typeName ? fmt(t.documents.upload.to, { name: typeName }) : t.documents.upload.desc}
      onFiles={upload}
    />
  )
}

export function DropZone({
  onFiles,
  busy,
  hint,
  compact,
}: {
  onFiles: (files: File[]) => void
  busy?: string | null
  hint: string
  compact?: boolean
}) {
  const { t } = useI18n()
  const input = useRef<HTMLInputElement>(null)
  const [over, setOver] = useState(false)

  const take = (list: FileList | null) => {
    const files = Array.from(list ?? [])
    if (files.length && !busy) onFiles(files)
  }
  const onDrag = (e: DragEvent, active: boolean) => {
    e.preventDefault()
    setOver(active)
  }

  return (
    <>
      <button
        type="button"
        disabled={!!busy}
        onClick={() => input.current?.click()}
        onDragOver={(e) => onDrag(e, true)}
        onDragLeave={(e) => onDrag(e, false)}
        onDrop={(e) => {
          onDrag(e, false)
          take(e.dataTransfer.files)
        }}
        className={cn(
          'flex w-full items-center justify-center gap-3 rounded-[10px] border border-dashed px-4 text-start transition-colors outline-none focus-visible:ring-[3px] focus-visible:ring-(--wb-ring)',
          compact ? 'py-3' : 'py-5',
          over ? 'border-brand-500 bg-accent-soft' : 'border-line-strong hover:bg-surface-2/60',
        )}
      >
        {busy ? <Spinner className="size-4 text-brand-500" /> : <Upload className="size-4 shrink-0 text-muted" />}
        <span className="min-w-0">
          <span className="block text-[13px] font-medium text-fg">{busy ?? t.documents.upload.title}</span>
          {!busy && <span className="block text-[12px] text-muted">{hint}</span>}
        </span>
      </button>
      <input
        ref={input}
        type="file"
        multiple
        accept={ACCEPT}
        className="hidden"
        onChange={(e) => {
          take(e.target.files)
          e.target.value = ''
        }}
      />
    </>
  )
}

/** Small preview that loads when it scrolls into view. */
export function Thumbnail({ projectId, fileId, className }: { projectId: string; fileId: string; className?: string }) {
  const ref = useRef<HTMLDivElement>(null)
  const [visible, setVisible] = useState(false)
  useEffect(() => {
    const el = ref.current
    if (!el) return
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          setVisible(true)
          observer.disconnect()
        }
      },
      { rootMargin: '200px' },
    )
    observer.observe(el)
    return () => observer.disconnect()
  }, [])
  const image = usePageImage(projectId, visible ? fileId : null, 1, 320)
  return (
    <div ref={ref} className={cn('flex items-center justify-center overflow-hidden bg-surface-2', className)}>
      {image.url ? (
        <img src={image.url} alt="" className="size-full object-contain" draggable={false} />
      ) : image.failed ? (
        <ImageOff className="size-4 text-subtle" />
      ) : null}
    </div>
  )
}

export type Overlay = {
  key: string
  left: number
  top: number
  width: number
  height: number
  color: string
  label: string
  active?: boolean
}
type Box = { left: number; top: number; width: number; height: number }

/** A page with boxes over it. With `onDraw`, dragging on the page draws a new box (all values in 0..1). */
export function PageView({
  projectId,
  fileId,
  pageCount,
  page,
  onPage,
  overlays = [],
  onSelect,
  onDraw,
  toolbar,
}: {
  projectId: string
  fileId: string
  pageCount: number
  page: number
  onPage: (page: number) => void
  overlays?: Overlay[]
  onSelect?: (key: string) => void
  onDraw?: (box: Box) => void
  toolbar?: ReactNode
}) {
  const { t } = useI18n()
  const image = usePageImage(projectId, fileId, page)
  const surface = useRef<HTMLDivElement>(null)
  const start = useRef<{ x: number; y: number } | null>(null)
  const [draft, setDraft] = useState<Box | null>(null)
  const [zoom, setZoom] = useState(1)

  const point = (e: React.PointerEvent) => {
    const r = surface.current!.getBoundingClientRect()
    const clamp = (v: number) => Math.min(1, Math.max(0, v))
    return { x: clamp((e.clientX - r.left) / r.width), y: clamp((e.clientY - r.top) / r.height) }
  }

  return (
    <div className="h-fit min-w-0 overflow-hidden rounded-[10px] border border-line">
      <div className="flex min-h-10 flex-wrap items-center gap-2 border-b border-line px-3 py-1.5">
        {pageCount > 1 && (
          <div className="flex items-center gap-1 text-[12.5px] text-muted">
            <Button variant="ghost" size="sm" disabled={page <= 1} onClick={() => onPage(page - 1)}>
              {t.common.previous}
            </Button>
            <span className="tabular-nums">{fmt(t.documents.files.page, { n: page, total: pageCount })}</span>
            <Button variant="ghost" size="sm" disabled={page >= pageCount} onClick={() => onPage(page + 1)}>
              {t.common.next}
            </Button>
          </div>
        )}
        <div className="min-w-0 flex-1 text-[12.5px] text-muted">{toolbar}</div>
        <Button
          variant="ghost"
          size="icon-sm"
          disabled={zoom <= 1}
          onClick={() => setZoom((z) => z - 0.5)}
          aria-label={t.documents.fields.zoomOut}
          title={t.documents.fields.zoomOut}
          icon={<Minus />}
        />
        <Button
          variant="ghost"
          size="icon-sm"
          disabled={zoom >= 3}
          onClick={() => setZoom((z) => z + 0.5)}
          aria-label={t.documents.fields.zoomIn}
          title={t.documents.fields.zoomIn}
          icon={<Plus />}
        />
      </div>
      <div dir="ltr" className="max-h-[70vh] min-h-48 overflow-auto bg-surface-2 p-3">
        {image.failed ? (
          <p className="py-16 text-center text-[13px] text-muted">{t.documents.files.imageFailed}</p>
        ) : !image.url ? (
          <div className="flex justify-center py-16">
            <Spinner className="size-5 text-brand-500" />
          </div>
        ) : (
          <div
            ref={surface}
            className={cn('relative mx-auto select-none', onDraw && 'cursor-crosshair touch-none')}
            style={{ width: `${zoom * 100}%` }}
            onPointerDown={(e) => {
              if (!onDraw || e.button !== 0) return
              e.currentTarget.setPointerCapture(e.pointerId)
              start.current = point(e)
            }}
            onPointerMove={(e) => {
              if (!start.current) return
              const p = point(e)
              setDraft({
                left: Math.min(p.x, start.current.x),
                top: Math.min(p.y, start.current.y),
                width: Math.abs(p.x - start.current.x),
                height: Math.abs(p.y - start.current.y),
              })
            }}
            onPointerUp={() => {
              // A tiny drag is a click, not a box.
              if (draft && draft.width > 0.004 && draft.height > 0.004) onDraw?.(draft)
              start.current = null
              setDraft(null)
            }}
            onPointerCancel={() => {
              start.current = null
              setDraft(null)
            }}
          >
            <img src={image.url} alt="" className="block w-full" draggable={false} />
            {overlays.map((o) => (
              <button
                key={o.key}
                type="button"
                title={o.label}
                aria-label={o.label}
                tabIndex={onSelect ? 0 : -1}
                onClick={() => onSelect?.(o.key)}
                className="absolute rounded-[2px] outline-none focus-visible:ring-[3px] focus-visible:ring-(--wb-ring)"
                style={{
                  left: `${o.left * 100}%`,
                  top: `${o.top * 100}%`,
                  width: `${o.width * 100}%`,
                  height: `${o.height * 100}%`,
                  border: `${o.active ? 2 : 1.5}px solid ${o.color}`,
                  background: `${o.color}${o.active ? '40' : '1f'}`,
                }}
              />
            ))}
            {draft && (
              <div
                className="pointer-events-none absolute border-2 border-brand-500 bg-brand-500/15"
                style={{
                  left: `${draft.left * 100}%`,
                  top: `${draft.top * 100}%`,
                  width: `${draft.width * 100}%`,
                  height: `${draft.height * 100}%`,
                }}
              />
            )}
          </div>
        )}
      </div>
    </div>
  )
}
