// Document intelligence shapes, mirrors docs/API.md.
import { useEffect, useState } from 'react'
import { api } from './api'

export type ProjectKind = 'classification' | 'extraction'
export type DocProject = {
  id: string
  kind: ProjectKind
  name: string
  slug: string
  description: string
  reading_model_id: string | null
  reading_model_label: string | null
  min_confidence: number
  file_count: number
  active_model: string | null
  review_count: number
  created_at: string
}

export type DocType = {
  id: string
  name: string
  description: string
  min_confidence: number | null
  extraction_project_id: string | null
  created_at: string
}

export const VALUE_TYPES = ['string', 'number', 'integer', 'date', 'nationalId'] as const
export type ValueType = (typeof VALUE_TYPES)[number]
export const FIELD_KINDS = ['field', 'selectionMark', 'signature', 'table'] as const
export type FieldKind = (typeof FIELD_KINDS)[number]
export type TableColumn = { name: string; value_type: ValueType }
export type DocField = {
  id: string
  name: string
  kind: FieldKind
  value_type: ValueType
  columns: TableColumn[]
  color: string
  position: number
}
export const MARK_STATES: Partial<Record<FieldKind, [string, string]>> = {
  selectionMark: ['selected', 'unselected'],
  signature: ['signed', 'unsigned'],
}

export type PageSize = { width: number; height: number; unit: 'pixel' | 'inch' }
export type DocFile = {
  id: string
  filename: string
  content_type: string
  size_bytes: number
  pages: PageSize[]
  doc_type_id: string | null
  held_out: boolean
  label_count: number
  created_at: string
}

/** x1, y1, … x4, y4 in 0..1 of the page. */
export type Polygon = number[]
export type Region = { page: number; polygon: Polygon }
export type DocLabel = {
  field_id: string
  row: number | null
  column: string | null
  value: string
  regions: Region[]
}

type Score = { samples: number; correct: number; labels?: number }
export type ModelMetrics = Score & {
  method: 'cross_validation'
  folds: number
  types?: Record<string, { samples: number; correct: number; predicted: Record<string, number> }>
  fields?: Record<string, { correct: number; labels: number }>
  held_out?: Score
  warnings?: Warning[]
  files_without_text?: string[]
}
export type DocModel = {
  id: string
  project_id: string
  project_name: string
  kind: ProjectKind
  name: string
  version: number
  description: string
  status: 'training' | 'ready' | 'failed'
  error: string | null
  is_active: boolean
  metrics: ModelMetrics | null
  pages_done: number
  pages_total: number
  trained_at: string | null
  created_at: string
}

export type Readiness = {
  reading_model: boolean
  minimum: number
  items: { name: string; samples: number; held_out: number }[]
  problems: string[]
}

export type RunStatus = 'queued' | 'running' | 'succeeded' | 'rejected' | 'needs_review' | 'failed'
export type DocRun = {
  id: string
  project_id: string
  file_id: string
  filename: string
  pages: PageSize[]
  kind: 'classify' | 'extract' | 'workflow'
  source: 'studio' | 'api'
  model: string
  status: RunStatus
  reason: string | null
  error: string | null
  expected_type: string | null
  detected_type: string | null
  confidence: number | null
  split: 'none' | 'auto' | 'perPage'
  created_at: string
}

export type Warning = { code: string; field?: string; page?: number; message?: string }
export type BoundingRegion = { pageNumber: number; polygon: Polygon }
export type FieldValue = {
  type: string
  content?: string
  confidence?: number | null
  boundingRegions?: BoundingRegion[]
  valueString?: string
  valueNumber?: number
  valueInteger?: number
  valueDate?: string
  valueSelectionMark?: string
  valueSignature?: string
  valueArray?: { type: 'object'; valueObject: Record<string, FieldValue> }[]
}
export type ResultDocument = {
  docType: string | null
  confidence: number | null
  reason?: string | null
  boundingRegions: BoundingRegion[]
  fields?: Record<string, FieldValue>
  scores?: Record<string, number>
}
export type RunResponse = {
  status: RunStatus
  fields: Record<string, FieldValue> | null
  reviewed: boolean
  analyzeResult?: {
    content: string
    pages: { pageNumber: number; width: number; height: number; words: { content: string; confidence: number | null }[] }[]
    documents: ResultDocument[]
    warnings?: Warning[]
  }
}
export type DocRunDetail = DocRun & { response: RunResponse }

export const isOpen = (run: { status: RunStatus }) => run.status === 'queued' || run.status === 'running'

/** Everything of a run that is a typed value rather than the recognised text itself. */
export function typedValue(field: FieldValue): string | null {
  const value =
    field.valueDate ?? field.valueNumber ?? field.valueInteger ?? field.valueSelectionMark ?? field.valueSignature
  if (value !== undefined) return String(value)
  return field.valueString !== undefined && field.valueString !== field.content ? field.valueString : null
}

export function boxOf(polygon: Polygon): { left: number; top: number; width: number; height: number } {
  const xs = polygon.filter((_, i) => i % 2 === 0)
  const ys = polygon.filter((_, i) => i % 2 === 1)
  const left = Math.min(...xs)
  const top = Math.min(...ys)
  return { left, top, width: Math.max(...xs) - left, height: Math.max(...ys) - top }
}

/** Page image as an object URL (images need the access token, so <img src> cannot load them directly). */
export function usePageImage(projectId: string, fileId: string | null, page = 1, thumbnail?: number) {
  const [state, setState] = useState<{ url: string | null; failed: boolean }>({ url: null, failed: false })
  useEffect(() => {
    setState({ url: null, failed: false })
    if (!fileId) return
    const ctrl = new AbortController()
    let url: string | null = null
    const size = thumbnail ? `?thumbnail=${thumbnail}` : ''
    api.blob(`/api/documents/projects/${projectId}/files/${fileId}/pages/${page}/image${size}`, ctrl.signal).then(
      (blob) => {
        if (ctrl.signal.aborted) return
        url = URL.createObjectURL(blob)
        setState({ url, failed: false })
      },
      () => {
        if (!ctrl.signal.aborted) setState({ url: null, failed: true })
      },
    )
    return () => {
      ctrl.abort()
      if (url) URL.revokeObjectURL(url)
    }
  }, [projectId, fileId, page, thumbnail])
  return state
}
