/** Calls to /api/v1/admin/*. The backend rejects these for anyone but SUPER_ADMIN. */
import { apiRequest } from '../../../lib/api/httpClient'
import type { Page } from '../../../lib/api/types'
import type { User, UserRole, UserStatus } from '../../auth/types'
import type { FeedProvider, JobProvider } from '../../jobs/types'

export interface UserListQuery {
  page: number
  pageSize: number
  search?: string
  role?: UserRole | ''
  status?: UserStatus | ''
}

/** Mirrors backend `AuditLogEntry`. */
export interface AuditLogEntry {
  id: string
  action: string
  actor_id: string | null
  target_type: string | null
  target_id: string | null
  metadata: Record<string, unknown>
  ip_address: string | null
  correlation_id: string | null
  created_at: string
}

export const AUDIT_ACTIONS = [
  'USER_REGISTERED',
  'LOGIN_SUCCEEDED',
  'LOGIN_FAILED',
  'LOGOUT',
  'PASSWORD_CHANGED',
  'PASSWORD_RESET_REQUESTED',
  'PASSWORD_RESET_COMPLETED',
  'REFRESH_TOKEN_REUSE_DETECTED',
  'USER_SUSPENDED',
  'USER_REACTIVATED',
  'SUPER_ADMIN_CREATED',
  'INVITATION_CREATED',
  'INVITATION_REVOKED',
  'RESUME_UPLOADED',
  'RESUME_DELETED',
  'JOB_SOURCE_CREATED',
  'JOB_SOURCE_UPDATED',
  'JOB_SOURCE_DELETED',
  'JOB_SOURCE_SYNCED',
] as const

/** Mirrors backend `InvitationStatus`. */
export type InvitationStatus = 'PENDING' | 'ACCEPTED' | 'REVOKED' | 'EXPIRED'

/** Mirrors backend `InvitationResponse`. */
export interface Invitation {
  id: string
  email: string
  status: InvitationStatus
  email_sent: boolean
  created_at: string
  expires_at: string
  accepted_at: string | null
}

/** Returned once, when the invitation is created. */
export interface CreatedInvitation extends Invitation {
  invite_link: string
}

/** Mirrors backend `SourceHealth`. */
export type SourceHealth = 'NEVER_SYNCED' | 'HEALTHY' | 'FAILING' | 'DISABLED'

/** Mirrors backend `JobSourceResponse`. */
export interface JobSource {
  id: string
  provider: JobProvider
  board_token: string
  company_name: string
  is_enabled: boolean
  health: SourceHealth
  board_url: string
  created_at: string
  sync: {
    status: 'IDLE' | 'RUNNING'
    last_started_at: string | null
    last_finished_at: string | null
    last_success_at: string | null
    last_error: string | null
    consecutive_failures: number
    jobs_active: number
    jobs_added_last_run: number
    jobs_closed_last_run: number
  }
}

/** Mirrors backend `SuggestedBoardResponse`: a starter company not added yet. */
export interface SuggestedBoard {
  provider: JobProvider
  board_token: string
  company_name: string
  group: 'INDIA' | 'AI' | 'GLOBAL'
  board_url: string
}

/** Mirrors backend `JobFeedResponse`: a job search feed (jobs from many companies). */
export interface JobFeed {
  provider: FeedProvider
  name: string
  country: string
  /** Its API key is in the backend settings. */
  configured: boolean
  /** Set once added as a job source. */
  source_id: string | null
}

/** Mirrors backend `SyncResultResponse`. */
export interface SyncResult {
  source: JobSource
  succeeded: boolean
  added: number
  closed: number
  seen: number
  error: string | null
}

export const adminApi = {
  listUsers: (query: UserListQuery, signal?: AbortSignal) =>
    apiRequest<Page<User>>('/admin/users', {
      query: {
        page: query.page,
        page_size: query.pageSize,
        search: query.search,
        role: query.role,
        status: query.status,
      },
      signal,
    }),

  suspendUser: (userId: string, reason: string) =>
    apiRequest<User>(`/admin/users/${encodeURIComponent(userId)}/suspend`, {
      method: 'POST',
      body: { reason },
    }),

  reactivateUser: (userId: string) =>
    apiRequest<User>(`/admin/users/${encodeURIComponent(userId)}/reactivate`, { method: 'POST' }),

  createInvitation: (email: string) =>
    apiRequest<CreatedInvitation>('/admin/invitations', { method: 'POST', body: { email } }),

  listInvitations: (query: { page: number; pageSize: number }, signal?: AbortSignal) =>
    apiRequest<Page<Invitation>>('/admin/invitations', {
      query: { page: query.page, page_size: query.pageSize },
      signal,
    }),

  revokeInvitation: (invitationId: string) =>
    apiRequest<Invitation>(`/admin/invitations/${encodeURIComponent(invitationId)}/revoke`, { method: 'POST' }),

  listJobSources: (signal?: AbortSignal) => apiRequest<JobSource[]>('/admin/job-sources', { signal }),

  listSuggestedJobSources: (signal?: AbortSignal) =>
    apiRequest<SuggestedBoard[]>('/admin/job-sources/suggestions', { signal }),

  addAllSuggestedJobSources: () =>
    apiRequest<{ status: 'started' | 'nothing_to_add'; count: number }>('/admin/job-sources/suggestions/add-all', {
      method: 'POST',
    }),

  listJobFeeds: (signal?: AbortSignal) => apiRequest<JobFeed[]>('/admin/job-sources/feeds', { signal }),

  addJobSource: (input: { provider: JobProvider; board_token: string; company_name: string }) =>
    apiRequest<SyncResult>('/admin/job-sources', { method: 'POST', body: input }),

  updateJobSource: (sourceId: string, changes: { company_name?: string; is_enabled?: boolean }) =>
    apiRequest<JobSource>(`/admin/job-sources/${encodeURIComponent(sourceId)}`, { method: 'PATCH', body: changes }),

  deleteJobSource: (sourceId: string) =>
    apiRequest<void>(`/admin/job-sources/${encodeURIComponent(sourceId)}`, { method: 'DELETE' }),

  syncJobSource: (sourceId: string) =>
    apiRequest<SyncResult>(`/admin/job-sources/${encodeURIComponent(sourceId)}/sync`, { method: 'POST' }),

  syncAllJobSources: () => apiRequest<{ status: string }>('/admin/job-sources/sync-all', { method: 'POST' }),

  listAuditLogs: (query: { page: number; pageSize: number; action?: string }, signal?: AbortSignal) =>
    apiRequest<Page<AuditLogEntry>>('/admin/audit-logs', {
      query: { page: query.page, page_size: query.pageSize, action: query.action },
      signal,
    }),
}
