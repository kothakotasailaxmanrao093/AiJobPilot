import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { ApiError } from '../../../lib/api/apiError'
import { buildAuthValue, buildUser, jsonResponse, renderWithAuth } from '../../../test/testUtils'
import { ForgotPasswordPage } from './ForgotPasswordPage'
import { LoginPage } from './LoginPage'
import { RegisterPage } from './RegisterPage'

describe('LoginPage', () => {
  it('signs in and goes to the dashboard', async () => {
    const login = vi.fn().mockResolvedValue(buildUser())
    renderWithAuth(<LoginPage />, { auth: buildAuthValue({ status: 'anonymous', user: null, login }), path: '/login' })

    await userEvent.type(screen.getByLabelText('Email'), ' ada@example.com ')
    await userEvent.type(screen.getByLabelText('Password'), 'correct-horse-battery')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))

    expect(login).toHaveBeenCalledWith({ email: 'ada@example.com', password: 'correct-horse-battery' })
    expect(await screen.findByText('Dashboard route')).toBeInTheDocument()
  })

  it('shows the API error and stays on the page when credentials are wrong', async () => {
    const login = vi
      .fn()
      .mockRejectedValue(new ApiError({ status: 401, code: 'invalid_credentials', message: 'Email or password is incorrect.' }))
    renderWithAuth(<LoginPage />, { auth: buildAuthValue({ status: 'anonymous', user: null, login }), path: '/login' })

    await userEvent.type(screen.getByLabelText('Email'), 'ada@example.com')
    await userEvent.type(screen.getByLabelText('Password'), 'wrong-password')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Email or password is incorrect.')
    expect(screen.getByRole('button', { name: 'Sign in' })).toBeEnabled()
  })

  it('keeps the submit button disabled until both fields are filled', () => {
    renderWithAuth(<LoginPage />, { auth: buildAuthValue({ status: 'anonymous', user: null }), path: '/login' })

    expect(screen.getByRole('button', { name: 'Sign in' })).toBeDisabled()
  })

  it('lets the user reveal the password', async () => {
    renderWithAuth(<LoginPage />, { auth: buildAuthValue({ status: 'anonymous', user: null }), path: '/login' })
    const passwordInput = screen.getByLabelText('Password')

    await userEvent.click(screen.getByRole('button', { name: 'Show password' }))

    expect(passwordInput).toHaveAttribute('type', 'text')
  })
})

describe('RegisterPage', () => {
  const INVITE_TOKEN = 'invite-token-0123456789abcdef'
  const invitePath = `/accept-invite?token=${INVITE_TOKEN}`

  function renderInvitePage(register = vi.fn()) {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(jsonResponse(200, { email: 'ada@example.com', expires_at: '2027-01-04T10:00:00Z' })),
    )
    renderWithAuth(<RegisterPage />, {
      auth: buildAuthValue({ status: 'anonymous', user: null, register }),
      path: invitePath,
      routePath: '/accept-invite',
    })
  }

  it('explains that sign-up is invite-only when there is no invite link', () => {
    renderWithAuth(<RegisterPage />, { auth: buildAuthValue({ status: 'anonymous', user: null }), path: '/register' })

    expect(screen.getByText('JobPilot is invite-only')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Create account' })).not.toBeInTheDocument()
  })

  it('shows the invited email read-only and validates before calling the API', async () => {
    const register = vi.fn()
    renderInvitePage(register)

    const emailInput = await screen.findByLabelText('Email')
    expect(emailInput).toHaveValue('ada@example.com')
    expect(emailInput).toHaveAttribute('readonly')
    await userEvent.type(screen.getByLabelText('Password'), 'short')
    await userEvent.click(screen.getByRole('button', { name: 'Create account' }))

    expect(register).not.toHaveBeenCalled()
    expect(screen.getByText('Enter your name.')).toBeInTheDocument()
    expect(screen.getByText(/at least 10 characters/i, { selector: '[role=alert]' })).toBeInTheDocument()
  })

  it('registers with the invitation token and browser timezone, never a role or email', async () => {
    const register = vi.fn().mockResolvedValue(buildUser())
    renderInvitePage(register)

    await userEvent.type(await screen.findByLabelText('Full name'), 'Ada Lovelace')
    await userEvent.type(screen.getByLabelText('Password'), 'correct-horse-battery')
    await userEvent.click(screen.getByRole('button', { name: 'Create account' }))

    const submitted = register.mock.calls[0][0] as Record<string, unknown>
    expect(Object.keys(submitted).sort()).toEqual(['full_name', 'invitation_token', 'password', 'timezone'])
    expect(submitted.invitation_token).toBe(INVITE_TOKEN)
    expect(await screen.findByText('Dashboard route')).toBeInTheDocument()
  })

  it('tells the visitor when the invitation is no longer valid', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        jsonResponse(422, { error: { code: 'validation_failed', message: 'This invitation link is invalid, expired or already used.' } }),
      ),
    )
    renderWithAuth(<RegisterPage />, {
      auth: buildAuthValue({ status: 'anonymous', user: null }),
      path: invitePath,
      routePath: '/accept-invite',
    })

    expect(await screen.findByText('Invitation not valid')).toBeInTheDocument()
    expect(screen.getByText(/invalid, expired or already used/)).toBeInTheDocument()
  })
})

describe('ForgotPasswordPage', () => {
  it('shows the confirmation returned by the API', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(jsonResponse(202, { message: 'If an account exists for that email, a reset link is on its way.' })),
    )
    renderWithAuth(<ForgotPasswordPage />, { auth: buildAuthValue({ status: 'anonymous', user: null }), path: '/forgot-password' })

    await userEvent.type(screen.getByLabelText('Email'), 'ada@example.com')
    await userEvent.click(screen.getByRole('button', { name: 'Send reset link' }))

    expect(await screen.findByText(/a reset link is on its way/)).toBeInTheDocument()
  })
})
