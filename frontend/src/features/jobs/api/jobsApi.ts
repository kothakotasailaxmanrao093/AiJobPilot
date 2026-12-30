/** Calls to /api/v1/jobs. */
import { apiRequest } from '../../../lib/api/httpClient'
import type { Page } from '../../../lib/api/types'
import type { JobDetail, JobSearchQuery, JobSummary, ManualJobInput } from '../types'

export const jobsApi = {
  searchJobs: (query: JobSearchQuery, signal?: AbortSignal) =>
    apiRequest<Page<JobSummary>>('/jobs', {
      query: {
        page: query.page,
        page_size: query.pageSize,
        q: query.q,
        location: query.location,
        workplace: query.workplace,
        employment_type: query.employmentType,
        posted_within_days: query.postedWithinDays,
        hide_excluded_companies: query.hideExcludedCompanies === false ? false : undefined,
        added_by_me: query.addedByMe ? true : undefined,
      },
      signal,
    }),

  getJob: (jobId: string, signal?: AbortSignal) =>
    apiRequest<JobDetail>(`/jobs/${encodeURIComponent(jobId)}`, { signal }),

  /** Save a job seen elsewhere (LinkedIn, Naukri…). The link is stored, never opened. */
  addManualJob: (input: ManualJobInput) => apiRequest<JobDetail>('/jobs/manual', { method: 'POST', body: input }),

  /** Remove a job the user added by link. */
  deleteManualJob: (jobId: string) =>
    apiRequest<void>(`/jobs/${encodeURIComponent(jobId)}`, { method: 'DELETE' }),
}
