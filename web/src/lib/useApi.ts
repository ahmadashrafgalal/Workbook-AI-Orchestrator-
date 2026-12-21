import { useCallback, useEffect, useRef, useState, type Dispatch, type SetStateAction } from 'react'
import { api, ApiError } from './api'
import { errorMessage } from './utils'

export type ApiState<T> = {
  data: T | undefined
  error: string | null
  /** HTTP status of the last error (0 = network), or null. */
  errorStatus: number | null
  loading: boolean
  reload: () => Promise<void>
  setData: Dispatch<SetStateAction<T | undefined>>
}

/** Fetch a console API resource. Pass `null` to skip. */
export function useApi<T>(path: string | null): ApiState<T> {
  const [data, setData] = useState<T | undefined>(undefined)
  const [error, setError] = useState<string | null>(null)
  const [errorStatus, setErrorStatus] = useState<number | null>(null)
  const [loading, setLoading] = useState<boolean>(path !== null)
  const pathRef = useRef(path)
  pathRef.current = path

  const load = useCallback(async (signal?: AbortSignal) => {
    const p = pathRef.current
    if (p === null) return
    setLoading(true)
    try {
      const result = await api.get<T>(p, signal)
      if (signal?.aborted) return
      setData(result)
      setError(null)
      setErrorStatus(null)
    } catch (err) {
      if (signal?.aborted) return
      if (err instanceof DOMException && err.name === 'AbortError') return
      setError(errorMessage(err))
      setErrorStatus(err instanceof ApiError ? err.status : null)
    } finally {
      if (!signal?.aborted) setLoading(false)
    }
  }, [])

  useEffect(() => {
    if (path === null) {
      setLoading(false)
      return
    }
    const ctrl = new AbortController()
    void load(ctrl.signal)
    return () => ctrl.abort()
  }, [path, load])

  const reload = useCallback(() => load(), [load])

  return { data, error, errorStatus, loading, reload, setData }
}
