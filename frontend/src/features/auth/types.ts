/** Mirrors backend `UserRole`. */
export type UserRole = 'USER' | 'SUPER_ADMIN'

/** Mirrors backend `UserStatus`. */
export type UserStatus = 'ACTIVE' | 'SUSPENDED'

/** Mirrors backend `UserResponse`. */
export interface User {
  id: string
  email: string
  full_name: string
  role: UserRole
  status: UserStatus
  timezone: string
  created_at: string
  last_login_at: string | null
}

/** Mirrors backend `AuthResponse`. The refresh token is in an httpOnly cookie, not here. */
export interface AuthResponse {
  access_token: string
  token_type: 'bearer'
  expires_at: string
  user: User
}

/** Registration needs an invitation; the email comes from the invitation, not the form. */
export interface RegisterInput {
  invitation_token: string
  password: string
  full_name: string
  timezone: string
}

export interface LoginInput {
  email: string
  password: string
}

/** Mirrors backend `InvitationPreviewResponse`: what an invitee sees before signing up. */
export interface InvitationPreview {
  email: string
  expires_at: string
}
