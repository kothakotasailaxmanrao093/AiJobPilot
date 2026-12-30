import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { buildAuthValue, buildUser, jsonResponse, renderWithAuth } from '../../../test/testUtils'
import { AdminUsersPage } from './AdminUsersPage'

const admin = buildUser({ id: 'admin-1', role: 'SUPER_ADMIN', email: 'root@example.com', full_name: 'Root Admin' })
const member = buildUser({ id: 'user-2', email: 'grace@example.com', full_name: 'Grace Hopper' })

function page(items: unknown[], total = items.length) {
  return { items, total, page: 1, page_size: 20 }
}

function renderPage() {
  return renderWithAuth(<AdminUsersPage />, { auth: buildAuthValue({ user: admin }), path: '/app/admin/users' })
}

describe('AdminUsersPage', () => {
  it('lists users returned by the API', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse(200, page([admin, member]))))
    renderPage()

    expect(await screen.findByText('grace@example.com')).toBeInTheDocument()
    expect(screen.getByText('You')).toBeInTheDocument()
    expect(screen.getByText('1–2 of 2')).toBeInTheDocument()
  })

  it('shows an empty state when nobody matches', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse(200, page([]))))
    renderPage()

    expect(await screen.findByText('No users found')).toBeInTheDocument()
  })

  it('shows an error with a retry button when loading fails', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse(500, { error: { code: 'internal_error', message: 'Server exploded' } }))
      .mockResolvedValueOnce(jsonResponse(200, page([member])))
    vi.stubGlobal('fetch', fetchMock)
    renderPage()

    expect(await screen.findByText('Server exploded')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Retry' }))
    expect(await screen.findByText('grace@example.com')).toBeInTheDocument()
  })

  it('sends role and status filters to the API', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(200, page([member])))
    vi.stubGlobal('fetch', fetchMock)
    renderPage()
    await screen.findByText('grace@example.com')

    await userEvent.selectOptions(screen.getByLabelText('Status'), 'SUSPENDED')

    const lastUrl = fetchMock.mock.calls.at(-1)?.[0] as string
    expect(lastUrl).toContain('status=SUSPENDED')
    expect(lastUrl).toContain('page=1')
  })

  it('suspends a user with a reason and refreshes the list', async () => {
    const suspended = { ...member, status: 'SUSPENDED' }
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse(200, page([admin, member])))
      .mockResolvedValueOnce(jsonResponse(200, suspended))
      .mockResolvedValue(jsonResponse(200, page([admin, suspended])))
    vi.stubGlobal('fetch', fetchMock)
    renderPage()
    await screen.findByText('grace@example.com')

    await userEvent.click(screen.getByRole('button', { name: 'Suspend' }))
    const dialog = screen.getByRole('dialog', { name: 'Suspend user' })
    const confirmButton = within(dialog).getByRole('button', { name: 'Suspend user' })
    expect(confirmButton).toBeDisabled()
    await userEvent.type(within(dialog).getByLabelText('Reason'), 'Spam reports')
    await userEvent.click(confirmButton)

    expect(await screen.findByText('grace@example.com was suspended and signed out.')).toBeInTheDocument()
    const [suspendUrl, suspendInit] = fetchMock.mock.calls[1] as [string, RequestInit]
    expect(suspendUrl).toBe('/api/v1/admin/users/user-2/suspend')
    expect(JSON.parse(suspendInit.body as string)).toEqual({ reason: 'Spam reports' })
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })
})
