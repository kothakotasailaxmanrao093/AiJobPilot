/** Calls to /api/v1/matches and /api/v1/jobs/{id}/match. */
import { apiRequest } from '../../../lib/api/httpClient'
import type { JobMatch, MatchPage } from '../types'

export interface MatchQuery {
  page: number
  pageSize: number
  minScore?: number
  includeIneligible?: boolean
}

export const matchesApi = {
  listMatches: (query: MatchQuery, signal?: AbortSignal) =>
    apiRequest<MatchPage>('/matches', {
      query: {
        page: query.page,
        page_size: query.pageSize,
        min_score: query.minScore || undefined,
        include_ineligible: query.includeIneligible ? true : undefined,
      },
      signal,
    }),

  getJobMatch: (jobId: string, signal?: AbortSignal) =>
    apiRequest<JobMatch>(`/jobs/${encodeURIComponent(jobId)}/match`, { signal }),
}
