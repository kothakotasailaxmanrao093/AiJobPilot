import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { jsonResponse, renderWithAuth, routeFetch } from '../../../test/testUtils'
import { buildApplication } from '../testData'
import type { Application } from '../types'
import { ApplicationDetailPage } from './ApplicationDetailPage'

const resumes = [{ id: 'r1', filename: 'cv.pdf' }]

function renderWith(start: Application, extra: Record<string, (init: RequestInit) => Response> = {}) {
  const fetchMock = routeFetch({
    'GET /api/v1/applications/app-1': () => jsonResponse(200, start),
    'GET /api/v1/applications/app-1/events': () =>
      jsonResponse(200, [{ from_status: null, to_status: 'PREPARED', note: null, created_at: '2026-12-28T10:00:00Z' }]),
    'GET /api/v1/resumes': () => jsonResponse(200, resumes),
    ...extra,
  })
  renderWithAuth(<ApplicationDetailPage />, { path: '/app/applications/app-1', routePath: '/app/applications/:applicationId' })
  return { fetchMock }
}

describe('ApplicationDetailPage', () => {
  it('shows the packet, flags missing answers, and approves', async () => {
    let approved = false
    const { fetchMock } = renderWith(buildApplication(), {
      'POST /api/v1/applications/app-1/approve': () => {
        approved = true
        return jsonResponse(200, buildApplication({ status: 'APPROVED', allowed_next: ['PREPARED', 'SUBMITTED', 'WITHDRAWN'] }))
      },
    })

    expect(await screen.findByRole('heading', { name: 'Backend Engineer' })).toBeInTheDocument()
    expect(screen.getByLabelText('Cover letter')).toHaveValue('Dear Acme hiring team,\n\nDraft.')
    expect(screen.getByText(/Not in your profile: Work authorization/)).toBeInTheDocument()
    expect(screen.getByText('Ada Lovelace')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Approve application' }))
    expect(await screen.findByText(/Approved. Apply on the company site/)).toBeInTheDocument()
    expect(approved).toBe(true)
    expect(fetchMock.mock.calls.some(([url]) => String(url).includes('/submitted'))).toBe(false)
  })

  it('opens the company page and records "applied" only after the user confirms', async () => {
    const approvedApp = buildApplication({ status: 'APPROVED', allowed_next: ['PREPARED', 'SUBMITTED', 'WITHDRAWN'] })
    let sentBody: unknown = null
    renderWith(approvedApp, {
      'POST /api/v1/applications/app-1/submitted': (init) => {
        sentBody = JSON.parse(String(init.body))
        return jsonResponse(200, buildApplication({ status: 'SUBMITTED', allowed_next: ['INTERVIEWING', 'OFFER', 'REJECTED', 'WITHDRAWN'] }))
      },
    })

    const site = await screen.findByRole('link', { name: /Open company application page/ })
    expect(site).toHaveAttribute('href', 'https://jobs.example.com/1')
    expect(site).toHaveAttribute('rel', 'noopener noreferrer')

    await userEvent.click(screen.getByRole('button', { name: 'I have applied' }))
    const dialog = screen.getByRole('dialog')
    expect(within(dialog).getByText(/JobPilot does not submit for you/)).toBeInTheDocument()
    await userEvent.type(within(dialog).getByLabelText('Note (optional)'), 'Applied via their form')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Yes, I applied' }))

    expect(await screen.findByText(/Recorded as applied/)).toBeInTheDocument()
    expect(sentBody).toEqual({ note: 'Applied via their form' })
  })

  it('offers only the outcomes the server allows next', async () => {
    renderWith(buildApplication({ status: 'INTERVIEWING', allowed_next: ['OFFER', 'REJECTED', 'WITHDRAWN'] }))

    expect(await screen.findByRole('button', { name: 'Got an offer' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Rejected' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Interviewing' })).not.toBeInTheDocument()
    expect(screen.getByLabelText('Cover letter')).toHaveAttribute('readonly')
  })
})
