import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { jsonResponse, renderWithAuth, routeFetch } from '../../../test/testUtils'
import type { AppNotification } from '../api/notificationsApi'
import { NotificationsPage } from './NotificationsPage'

function buildNotification(overrides: Partial<AppNotification> = {}): AppNotification {
  return {
    id: 'n-1',
    kind: 'NEW_MATCHES',
    title: '2 new strong matches',
    body: 'Backend Engineer at Acme and 1 more.',
    link: '/app/matches',
    created_at: '2026-12-01T10:00:00Z',
    read_at: null,
    ...overrides,
  }
}

describe('NotificationsPage', () => {
  it('marks a notification read and follows its link', async () => {
    const reads: string[] = []
    routeFetch({
      'GET /api/v1/notifications': () => jsonResponse(200, { items: [buildNotification()], total: 1, page: 1, page_size: 20 }),
      'POST /api/v1/notifications/n-1/read': () => {
        reads.push('n-1')
        return new Response(null, { status: 204 })
      },
    })
    renderWithAuth(<NotificationsPage />, { path: '/app/notifications' })

    await userEvent.click(await screen.findByRole('button', { name: /Unread:\s*2 new strong matches/ }))
    expect(reads).toEqual(['n-1'])
  })

  it('marks everything read', async () => {
    let unread = true
    routeFetch({
      'GET /api/v1/notifications': () =>
        jsonResponse(200, {
          items: [buildNotification({ read_at: unread ? null : '2026-12-02T00:00:00Z' })],
          total: 1,
          page: 1,
          page_size: 20,
        }),
      'POST /api/v1/notifications/read-all': () => {
        unread = false
        return jsonResponse(200, { unread: 0 })
      },
    })
    renderWithAuth(<NotificationsPage />, { path: '/app/notifications' })

    await userEvent.click(await screen.findByRole('button', { name: 'Mark all as read' }))
    expect(await screen.findByRole('button', { name: /^2 new strong matches/ })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Mark all as read' })).not.toBeInTheDocument()
  })

  it('explains what will appear when there is nothing yet', async () => {
    routeFetch({ 'GET /api/v1/notifications': () => jsonResponse(200, { items: [], total: 0, page: 1, page_size: 20 }) })
    renderWithAuth(<NotificationsPage />, { path: '/app/notifications' })
    expect(await screen.findByText('No notifications')).toBeInTheDocument()
  })
})
