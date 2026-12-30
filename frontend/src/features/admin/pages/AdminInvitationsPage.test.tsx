import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { buildAuthValue, buildUser, jsonResponse, renderWithAuth } from '../../../test/testUtils'
import { AdminInvitationsPage } from './AdminInvitationsPage'

const admin = buildUser({ id: 'admin-1', role: 'SUPER_ADMIN' })

function invitation(overrides: Record<string, unknown> = {}) {
  return {
    id: 'inv-1',
    email: 'friend@example.com',
    status: 'PENDING',
    email_sent: true,
    created_at: '2026-12-28T10:00:00Z',
    expires_at: '2027-01-04T10:00:00Z',
    accepted_at: null,
    ...overrides,
  }
}

function page(items: unknown[]) {
  return { items, total: items.length, page: 1, page_size: 20 }
}

function renderPage() {
  return renderWithAuth(<AdminInvitationsPage />, { auth: buildAuthValue({ user: admin }), path: '/app/admin/invitations' })
}

describe('AdminInvitationsPage', () => {
  it('lists invitations with their status and only offers revoke for pending ones', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        jsonResponse(200, page([invitation(), invitation({ id: 'inv-2', email: 'done@example.com', status: 'ACCEPTED' })])),
      ),
    )
    renderPage()

    const pendingRow = (await screen.findByText('friend@example.com')).closest('tr') as HTMLElement
    const acceptedRow = screen.getByText('done@example.com').closest('tr') as HTMLElement
    expect(within(pendingRow).getByRole('button', { name: 'Revoke' })).toBeInTheDocument()
    expect(within(acceptedRow).queryByRole('button', { name: 'Revoke' })).not.toBeInTheDocument()
  })

  it('creates an invitation and shows the link to copy when the email could not be sent', async () => {
    const link = 'http://localhost:5173/accept-invite?token=abc'
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse(200, page([])))
      .mockResolvedValueOnce(jsonResponse(201, { ...invitation({ email_sent: false }), invite_link: link }))
      .mockResolvedValue(jsonResponse(200, page([invitation({ email_sent: false })])))
    vi.stubGlobal('fetch', fetchMock)
    renderPage()

    await screen.findByText('No invitations yet')
    await userEvent.click(screen.getAllByRole('button', { name: 'Invite user' })[0])
    const dialog = screen.getByRole('dialog')
    await userEvent.type(within(dialog).getByLabelText('Email'), 'friend@example.com')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Create invitation' }))

    expect(await screen.findByText('Invitation ready')).toBeInTheDocument()
    expect(screen.getByLabelText('Invite link')).toHaveValue(link)
    expect(screen.getByText(/email could not be sent/i)).toBeInTheDocument()
    const [, request] = fetchMock.mock.calls[1] as [string, RequestInit]
    expect(JSON.parse(String(request.body))).toEqual({ email: 'friend@example.com' })
  })
})
