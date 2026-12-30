/** Calls to /api/v1/admin/system/status and /api/v1/admin/automation-runs. */
import { apiRequest } from '../../../lib/api/httpClient'
import type { Page } from '../../../lib/api/types'

export type RunType = 'JOB_SYNC' | 'MATCH_REFRESH' | 'AUTO_PREPARE' | 'FOLLOW_UPS'
export type RunStatus = 'RUNNING' | 'SUCCEEDED' | 'FAILED'

export interface AutomationRun {
  id: string
  run_type: RunType
  user_id: string | null
  /** The user's email, for runs done for one user (null if the user was deleted). */
  user_email: string | null
  local_date: string
  status: RunStatus
  started_at: string
  finished_at: string | null
  count: number
  detail: string
}

export interface SystemStatus {
  cron_configured: boolean
  job_sources_by_health: Record<string, number>
  last_job_sync_at: string | null
  listed_jobs: number
  latest_runs: AutomationRun[]
  failed_runs_last_7_days: number
}

export const systemApi = {
  getStatus: (signal?: AbortSignal) => apiRequest<SystemStatus>('/admin/system/status', { signal }),
  listRuns: (query: { page: number; pageSize: number }, signal?: AbortSignal) =>
    apiRequest<Page<AutomationRun>>('/admin/automation-runs', {
      query: { page: query.page, page_size: query.pageSize },
      signal,
    }),
}
