import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { buildAuthValue, jsonResponse, renderWithAuth, routeFetch } from '../../../test/testUtils'
import { ProfilePage } from './ProfilePage'

const savedProfile = {
  headline: 'Backend engineer',
  phone: '+91 98765 43210',
  location: null,
  linkedin_url: null,
  github_url: null,
  portfolio_url: null,
  summary: null,
  skills: ['Python'],
  years_of_experience: 5,
  work_authorization: null,
  field_sources: {
    headline: { source: 'USER', resume_id: null, verified_at: '2026-12-28T10:00:00Z' },
    phone: { source: 'RESUME_EXTRACTION', resume_id: 'r1', verified_at: '2026-12-28T10:00:00Z' },
  },
  updated_at: '2026-12-28T10:00:00Z',
}

function renderPage() {
  return renderWithAuth(<ProfilePage />, { auth: buildAuthValue(), path: '/app/profile' })
}

describe('ProfilePage', () => {
  it('marks values that came from a resume', async () => {
    routeFetch({
      'GET /api/v1/profile': () => jsonResponse(200, savedProfile),
      'GET /api/v1/profile/experiences': () => jsonResponse(200, []),
    })
    renderPage()

    expect(await screen.findByDisplayValue('+91 98765 43210')).toBeInTheDocument()
    expect(screen.getAllByText('From resume')).toHaveLength(1)
    expect(screen.getByText('No roles yet')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Save profile' })).toBeDisabled()
  })

  it('saves edits, including skills added as chips', async () => {
    let sent: Record<string, unknown> | null = null
    routeFetch({
      'GET /api/v1/profile': () => jsonResponse(200, savedProfile),
      'GET /api/v1/profile/experiences': () => jsonResponse(200, []),
      'PUT /api/v1/profile': (init) => {
        sent = JSON.parse(String(init.body)) as Record<string, unknown>
        return jsonResponse(200, { ...savedProfile, ...sent, updated_at: '2026-12-28T11:00:00Z' })
      },
    })
    renderPage()

    const location = await screen.findByLabelText('Location')
    await userEvent.type(location, '  Hyderabad ')
    await userEvent.type(screen.getByLabelText(/^Skills/), 'FastAPI{Enter}python{Enter}')
    await userEvent.click(screen.getByRole('button', { name: 'Save profile' }))

    expect(await screen.findByText('Profile saved.')).toBeInTheDocument()
    expect(sent).toMatchObject({ location: 'Hyderabad', skills: ['Python', 'FastAPI'], years_of_experience: 5 })
  })

  it('adds a current role with a start month and no end month', async () => {
    let sent: Record<string, unknown> | null = null
    routeFetch({
      'GET /api/v1/profile': () => jsonResponse(200, savedProfile),
      'GET /api/v1/profile/experiences': () => jsonResponse(200, []),
      'POST /api/v1/profile/experiences': (init) => {
        sent = JSON.parse(String(init.body)) as Record<string, unknown>
        return jsonResponse(201, { ...sent, id: 'e1', source: 'USER', verified_at: '', updated_at: '' })
      },
    })
    renderPage()

    await userEvent.click(await screen.findByRole('button', { name: 'Add role' }))
    await userEvent.click(screen.getByRole('button', { name: 'Save role' }))
    expect(screen.getByText('Enter your job title.')).toBeInTheDocument()

    await userEvent.type(screen.getByLabelText('Job title'), 'Lead Engineer')
    await userEvent.type(screen.getByLabelText('Company'), 'Globex')
    await userEvent.type(screen.getByLabelText('Started'), '2022-04')
    await userEvent.click(screen.getByLabelText('I work here now'))
    await userEvent.click(screen.getByRole('button', { name: 'Save role' }))

    await screen.findByText('No roles yet')
    expect(sent).toEqual({
      title: 'Lead Engineer',
      company: 'Globex',
      location: null,
      start_month: '2022-04',
      end_month: null,
      description: null,
    })
  })
})
