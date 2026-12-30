/** Calls to /api/v1/notifications. */
import { apiRequest } from '../../../lib/api/httpClient'
import type { Page } from '../../../lib/api/types'

export interface AppNotification {
  id: string
  kind: 'NEW_MATCHES' | 'FOLLOW_UP' | 'AUTOMATION' | 'JOB_SOURCES'
  title: string
  body: string
  /** An in-app path, e.g. /app/matches?min=75 */
  link: string | null
  created_at: string
  read_at: string | null
}

export const notificationsApi = {
  list: (query: { page: number; pageSize: number; unreadOnly?: boolean }, signal?: AbortSignal) =>
    apiRequest<Page<AppNotification>>('/notifications', {
      query: { page: query.page, page_size: query.pageSize, unread_only: query.unreadOnly ? true : undefined },
      signal,
    }),
  unreadCount: (signal?: AbortSignal) => apiRequest<{ unread: number }>('/notifications/unread-count', { signal }),
  markRead: (id: string) => apiRequest<void>(`/notifications/${encodeURIComponent(id)}/read`, { method: 'POST' }),
  markAllRead: () => apiRequest<{ unread: number }>('/notifications/read-all', { method: 'POST' }),
}
