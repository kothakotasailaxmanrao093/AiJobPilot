/** Calls to /api/v1/automation. */
import { apiRequest } from '../../../lib/api/httpClient'

export interface AutomationSettings {
  enabled: boolean
  min_score: number
  daily_limit: number
  /** Lowest allowed min_score and highest allowed daily_limit (server-enforced). */
  min_score_floor: number
  daily_limit_cap: number
  updated_at: string | null
}

export type AutomationSettingsInput = Pick<AutomationSettings, 'enabled' | 'min_score' | 'daily_limit'>

export const automationApi = {
  getSettings: (signal?: AbortSignal) => apiRequest<AutomationSettings>('/automation/settings', { signal }),
  updateSettings: (input: AutomationSettingsInput) =>
    apiRequest<AutomationSettings>('/automation/settings', { method: 'PUT', body: input }),
}
