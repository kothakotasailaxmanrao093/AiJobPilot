/**
 * Loads data from the API and exposes loading / error / data state.
 *
 * Pass a loader memoised with useCallback; whenever it changes (because its
 * inputs changed) the data is fetched again and the stale request aborted.
 * Previous data stays visible while the next page loads, avoiding flicker.
 */
import { useCallback, useEffect, useState } from 'react'
import { describeError } from '../api/apiError'

export type ApiLoader<Data> = (signal: AbortSignal) => Promise<Data>

export interface ApiResource<Data> {
  data: Data | null
  errorMessage: string | null
  isLoading: boolean
  reload: () => void
}

interface Settled<Data> {
  loader: ApiLoader<Data>
  attempt: number
  data: Data | null
  errorMessage: string | null
}

export function useApiResource<Data>(loader: ApiLoader<Data>): ApiResource<Data> {
  const [attempt, setAttempt] = useState(0)
  const [settled, setSettled] = useState<Settled<Data> | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    loader(controller.signal).then(
      (data) => {
        if (!controller.signal.aborted) setSettled({ loader, attempt, data, errorMessage: null })
      },
      (error: unknown) => {
        if (controller.signal.aborted) return
        setSettled((previous) => ({
          loader,
          attempt,
          data: previous?.data ?? null,
          errorMessage: describeError(error),
        }))
      },
    )
    return () => controller.abort()
  }, [loader, attempt])

  const reload = useCallback(() => setAttempt((count) => count + 1), [])
  const isCurrent = settled !== null && settled.loader === loader && settled.attempt === attempt
  return {
    data: settled?.data ?? null,
    errorMessage: isCurrent ? settled.errorMessage : null,
    isLoading: !isCurrent,
    reload,
  }
}
