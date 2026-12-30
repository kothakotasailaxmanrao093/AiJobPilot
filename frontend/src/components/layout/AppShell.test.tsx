import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import { RequireRole } from '../../features/auth/components/RouteGuards'
import { AuthContext } from '../../features/auth/context/authContext'
import { buildAuthValue, buildUser, jsonResponse, routeFetch } from '../../test/testUtils'
import { AppShell } from './AppShell'

function renderShell(role: 'USER' | 'SUPER_ADMIN', path = '/app', unread = 0) {
  routeFetch({ 'GET /api/v1/notifications/unread-count': () => jsonResponse(200, { unread }) })
  const auth = buildAuthValue({ user: buildUser({ role }) })
  render(
    <AuthContext.Provider value={auth}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/app" element={<AppShell />}>
            <Route index element={<p>Dashboard content</p>} />
            <Route path="account" element={<p>Account content</p>} />
            <Route
              path="admin/users"
              element={
                <RequireRole roles={['SUPER_ADMIN']}>
                  <p>Admin users content</p>
                </RequireRole>
              }
            />
          </Route>
          <Route path="/login" element={<p>Login route</p>} />
        </Routes>
      </MemoryRouter>
    </AuthContext.Provider>,
  )
  return auth
}

describe('AppShell navigation', () => {
  it('hides administration links from regular users', () => {
    renderShell('USER')
    const navigation = screen.getByRole('complementary', { name: 'Main navigation' })

    expect(within(navigation).getByRole('link', { name: 'Dashboard' })).toBeInTheDocument()
    expect(within(navigation).queryByRole('link', { name: 'Users' })).not.toBeInTheDocument()
    expect(within(navigation).queryByText('Administration')).not.toBeInTheDocument()
  })

  it('shows administration links to super admins', () => {
    renderShell('SUPER_ADMIN')
    const navigation = screen.getByRole('complementary', { name: 'Main navigation' })

    expect(within(navigation).getByRole('link', { name: 'Users' })).toBeInTheDocument()
    expect(within(navigation).getByRole('link', { name: 'Audit log' })).toBeInTheDocument()
    expect(within(navigation).getByRole('link', { name: 'Invitations' })).toBeInTheDocument()
  })

  it('redirects a regular user away from an admin URL typed by hand', () => {
    renderShell('USER', '/app/admin/users')

    expect(screen.queryByText('Admin users content')).not.toBeInTheDocument()
    expect(screen.getByText('Dashboard content')).toBeInTheDocument()
  })

  it('opens the mobile drawer and closes it after navigating', async () => {
    renderShell('USER')
    const menuButton = screen.getByRole('button', { name: 'Open navigation' })
    expect(menuButton).toHaveAttribute('aria-expanded', 'false')

    await userEvent.click(menuButton)
    expect(menuButton).toHaveAttribute('aria-expanded', 'true')

    await userEvent.click(screen.getByRole('link', { name: 'Account settings' }))
    expect(screen.getByText('Account content')).toBeInTheDocument()
    expect(menuButton).toHaveAttribute('aria-expanded', 'false')
  })

  it('closes the mobile drawer with Escape', async () => {
    renderShell('USER')
    const menuButton = screen.getByRole('button', { name: 'Open navigation' })

    await userEvent.click(menuButton)
    await userEvent.keyboard('{Escape}')

    expect(menuButton).toHaveAttribute('aria-expanded', 'false')
  })

  it('signs out and returns to the login page', async () => {
    const auth = renderShell('USER')

    await userEvent.click(screen.getByRole('button', { name: 'Sign out' }))

    expect(auth.logout).toHaveBeenCalled()
    expect(await screen.findByText('Login route')).toBeInTheDocument()
  })

  it('shows the unread notification count on the bell', async () => {
    renderShell('USER', '/app', 3)
    const bell = await screen.findByRole('link', { name: 'Notifications, 3 unread' })
    expect(bell).toHaveAttribute('href', '/app/notifications')
  })
})
