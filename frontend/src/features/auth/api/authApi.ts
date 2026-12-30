/** Calls to /api/v1/auth/*. */
import { apiRequest } from '../../../lib/api/httpClient'
import type { AuthResponse, InvitationPreview, LoginInput, RegisterInput } from '../types'

interface MessageResponse {
  message: string
}

export const authApi = {
  register: (input: RegisterInput) =>
    apiRequest<AuthResponse>('/auth/register', { method: 'POST', body: input, authenticated: false }),

  /** The token goes in the body, not the URL, so it stays out of server logs. */
  lookUpInvitation: (token: string, signal?: AbortSignal) =>
    apiRequest<InvitationPreview>('/auth/invitations/lookup', {
      method: 'POST',
      body: { token },
      authenticated: false,
      signal,
    }),

  login: (input: LoginInput) =>
    apiRequest<AuthResponse>('/auth/login', { method: 'POST', body: input, authenticated: false }),

  /** Uses the httpOnly refresh cookie; no body needed. */
  refresh: () => apiRequest<AuthResponse>('/auth/refresh', { method: 'POST', authenticated: false }),

  logout: () => apiRequest<void>('/auth/logout', { method: 'POST', authenticated: false }),

  requestPasswordReset: (email: string) =>
    apiRequest<MessageResponse>('/auth/forgot-password', {
      method: 'POST',
      body: { email },
      authenticated: false,
    }),

  resetPassword: (token: string, newPassword: string) =>
    apiRequest<MessageResponse>('/auth/reset-password', {
      method: 'POST',
      body: { token, new_password: newPassword },
      authenticated: false,
    }),

  changePassword: (currentPassword: string, newPassword: string) =>
    apiRequest<void>('/auth/change-password', {
      method: 'POST',
      body: { current_password: currentPassword, new_password: newPassword },
    }),
}
