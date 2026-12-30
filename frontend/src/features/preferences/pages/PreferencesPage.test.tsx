import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { buildAuthValue, jsonResponse, renderWithAuth, routeFetch } from '../../../test/testUtils'
import { PreferencesPage } from './PreferencesPage'

const defaults = {
  desired_titles: [],
  locations: [],
  workplace: 'ANY',
  employment_types: ['FULL_TIME'],
  minimum_salary: null,
  salary_currency: null,
  excluded_companies: [],
  updated_at: null,
}

describe('PreferencesPage', () => {
  it('saves preferences and sends no currency when no salary is set', async () => {
    let sent: Record<string, unknown> | null = null
    routeFetch({
      'GET /api/v1/preferences': () => jsonResponse(200, defaults),
      'PUT /api/v1/preferences': (init) => {
        sent = JSON.parse(String(init.body)) as Record<string, unknown>
        return jsonResponse(200, { ...sent, updated_at: '2026-12-28T10:00:00Z' })
      },
    })
    renderWithAuth(<PreferencesPage />, { auth: buildAuthValue(), path: '/app/preferences' })

    expect(await screen.findByText('Not saved yet. These are the defaults.')).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Job titles'), 'Backend Engineer{Enter}')
    await userEvent.selectOptions(screen.getByLabelText('Workplace'), 'REMOTE_ONLY')
    await userEvent.click(screen.getByLabelText('Contract'))
    await userEvent.click(screen.getByRole('button', { name: 'Save preferences' }))

    expect(await screen.findByText('Preferences saved.')).toBeInTheDocument()
    expect(sent).toEqual({
      desired_titles: ['Backend Engineer'],
      locations: [],
      workplace: 'REMOTE_ONLY',
      employment_types: ['FULL_TIME', 'CONTRACT'],
      minimum_salary: null,
      salary_currency: null,
      excluded_companies: [],
    })
  })

  it('requires at least one type of work', async () => {
    const fetchMock = routeFetch({ 'GET /api/v1/preferences': () => jsonResponse(200, defaults) })
    renderWithAuth(<PreferencesPage />, { auth: buildAuthValue(), path: '/app/preferences' })

    await userEvent.click(await screen.findByLabelText('Full-time'))
    await userEvent.click(screen.getByRole('button', { name: 'Save preferences' }))

    expect(screen.getByText('Choose at least one type of work.')).toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })
})
