/** Calls to /api/v1/dashboard. */
import { apiRequest } from '../../../lib/api/httpClient'
import type { ApplicationStatus } from '../../applications/types'

export interface WeekCount {
  /** ISO date of the week's Monday (UTC). */
  week_start: string
  submitted: number
}

export interface DashboardSummary {
  applications_by_status: Record<ApplicationStatus, number>
  applications_to_do: number
  applied_total: number
  applied_last_30_days: number
  /** Share (0–1) of applications that got an answer; null until something is applied for. */
  response_rate: number | null
  submitted_per_week: WeekCount[]
  eligible_matches: number
  strong_matches: number
  strong_score: number
  best_match_score: number | null
  listed_jobs: number
}

export const dashboardApi = {
  getSummary: (signal?: AbortSignal) => apiRequest<DashboardSummary>('/dashboard/summary', { signal }),
}
