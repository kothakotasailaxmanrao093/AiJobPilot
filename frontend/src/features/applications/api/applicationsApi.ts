/** Calls to /api/v1/applications. Nothing here contacts an employer. */
import { apiRequest } from '../../../lib/api/httpClient'
import type { Page } from '../../../lib/api/types'
import type {
  Application,
  ApplicationEvent,
  ApplicationStatus,
  ApplicationSummary,
  BatchPrepareResult,
  PreparedApplication,
} from '../types'

const base = (id: string) => `/applications/${encodeURIComponent(id)}`

export const applicationsApi = {
  listApplications: (
    query: { page: number; pageSize: number; statuses?: ApplicationStatus[]; jobId?: string },
    signal?: AbortSignal,
  ) =>
    apiRequest<Page<ApplicationSummary>>('/applications', {
      query: { page: query.page, page_size: query.pageSize, status: query.statuses, job_id: query.jobId },
      signal,
    }),

  prepare: (jobId: string) =>
    apiRequest<PreparedApplication>('/applications', { method: 'POST', body: { job_id: jobId } }),

  /** Prepare drafts for every eligible match at or above `minScore`. Nothing is sent. */
  prepareForMatches: (minScore: number, limit: number) =>
    apiRequest<BatchPrepareResult>('/applications/prepare-matches', {
      method: 'POST',
      body: { min_score: minScore, limit },
    }),

  getApplication: (id: string, signal?: AbortSignal) => apiRequest<Application>(base(id), { signal }),

  update: (id: string, changes: { cover_letter?: string; notes?: string; resume_id?: string; clear_resume?: boolean }) =>
    apiRequest<Application>(base(id), { method: 'PATCH', body: changes }),

  approve: (id: string) => apiRequest<Application>(`${base(id)}/approve`, { method: 'POST' }),

  confirmSubmitted: (id: string, note?: string) =>
    apiRequest<Application>(`${base(id)}/submitted`, { method: 'POST', body: note ? { note } : undefined }),

  recordOutcome: (id: string, status: 'INTERVIEWING' | 'OFFER' | 'REJECTED', note?: string) =>
    apiRequest<Application>(`${base(id)}/outcome`, { method: 'POST', body: { status, note: note || undefined } }),

  withdraw: (id: string, note?: string) =>
    apiRequest<Application>(`${base(id)}/withdraw`, { method: 'POST', body: note ? { note } : undefined }),

  timeline: (id: string, signal?: AbortSignal) => apiRequest<ApplicationEvent[]>(`${base(id)}/events`, { signal }),
}
