/** Calls to /api/v1/users/me: the signed-in user's own account. */
import { apiRequest } from '../../../lib/api/httpClient'
import type { User } from '../../auth/types'

export interface AccountSettingsInput {
  full_name?: string
  timezone?: string
}

export const accountApi = {
  getCurrentUser: () => apiRequest<User>('/users/me'),
  updateSettings: (input: AccountSettingsInput) =>
    apiRequest<User>('/users/me', { method: 'PATCH', body: input }),
  /** A ZIP of everything stored about the user, including resume files. */
  exportData: () => apiRequest<Blob>('/users/me/export', { responseType: 'blob' }),
  /** Permanently deletes the account and all of its data. */
  deleteAccount: (password: string) =>
    apiRequest<void>('/users/me/delete', { method: 'POST', body: { password } }),
}
