/** Calls to /api/v1/preferences. */
import { apiRequest } from '../../../lib/api/httpClient'
import type { Preferences, PreferencesInput } from '../types'

export const preferencesApi = {
  getPreferences: (signal?: AbortSignal) => apiRequest<Preferences>('/preferences', { signal }),

  updatePreferences: (input: PreferencesInput) =>
    apiRequest<Preferences>('/preferences', { method: 'PUT', body: input }),
}
