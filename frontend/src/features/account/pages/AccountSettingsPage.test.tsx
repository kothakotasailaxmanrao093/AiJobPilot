import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { buildAuthValue, jsonResponse, renderWithAuth, routeFetch } from '../../../test/testUtils'
import { AccountSettingsPage } from './AccountSettingsPage'

const WRONG_PASSWORD = {
  error: {
    code: 'validation_error',
    message: 'Password is incorrect.',
    correlation_id: 'c-1',
    details: [{ field: 'password', message: 'Password is incorrect.' }],
  },
}

describe('AccountSettingsPage: your data', () => {
  it('deletes the account only with the right password, then signs out', async () => {
    const auth = buildAuthValue()
    const attempts: string[] = []
    routeFetch({
      'POST /api/v1/users/me/delete': (init) => {
        const { password } = JSON.parse(String(init.body))
        attempts.push(password)
        return password === 'right-passphrase'
          ? new Response(null, { status: 204 })
          : jsonResponse(422, WRONG_PASSWORD)
      },
    })
    renderWithAuth(<AccountSettingsPage />, { path: '/app/account', auth })

    await userEvent.click(screen.getByRole('button', { name: 'Delete account' }))
    const dialog = screen.getByRole('dialog', { name: 'Delete your account?' })
    const field = within(dialog).getByLabelText('Your password')
    await userEvent.type(field, 'wrong')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Delete everything' }))
    expect(await within(dialog).findByText('Password is incorrect.')).toBeInTheDocument()
    expect(auth.logout).not.toHaveBeenCalled()

    await userEvent.clear(field)
    await userEvent.type(field, 'right-passphrase')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Delete everything' }))

    await vi.waitFor(() => expect(auth.logout).toHaveBeenCalledOnce())
    expect(attempts).toEqual(['wrong', 'right-passphrase'])
  })

  it('can be cancelled without deleting anything', async () => {
    const fetchMock = routeFetch({})
    renderWithAuth(<AccountSettingsPage />, { path: '/app/account' })
    await userEvent.click(screen.getByRole('button', { name: 'Delete account' }))
    await userEvent.click(screen.getByRole('button', { name: 'Keep my account' }))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(fetchMock).not.toHaveBeenCalled()
  })
})
