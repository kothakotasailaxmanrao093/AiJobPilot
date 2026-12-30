import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { AuthContext } from '../../auth/context/authContext'
import { JobDetailPage } from '../../jobs/pages/JobDetailPage'
import { buildAuthValue, jsonResponse, renderWithAuth, routeFetch } from '../../../test/testUtils'
import { buildJobMatch, buildJobSummary, buildMatch, buildMatchPage } from '../testData'
import { MatchesPage } from './MatchesPage'

function lastQuery(fetchMock: ReturnType<typeof routeFetch>): URLSearchParams {
  const [url] = fetchMock.mock.calls.at(-1) as [string]
  return new URL(url, 'http://test').searchParams
}

describe('MatchesPage', () => {
  it('ranks matches with their score and the factors behind it', async () => {
    routeFetch({
      'GET /api/v1/matches': () =>
        jsonResponse(
          200,
          buildMatchPage([
            buildMatch(),
            buildMatch({
              score: 40,
              eligible: false,
              job: buildJobSummary({ id: 'job-2', title: 'Sales Engineer' }),
              checks: [{ key: 'COMPANY', label: 'Company', status: 'FAIL', reason: 'You excluded Acme in your preferences.' }],
            }),
          ]),
        ),
    })
    renderWithAuth(<MatchesPage />, { path: '/app/matches' })

    const strong = (await screen.findByRole('link', { name: 'Backend Engineer' })).closest('li') as HTMLElement
    expect(within(strong).getByRole('img', { name: 'Match score 82 out of 100: strong fit' })).toBeInTheDocument()
    expect(within(strong).getByText('Role: yes')).toBeInTheDocument()
    expect(within(strong).getByText('Skills: partly')).toBeInTheDocument()
    expect(within(strong).getByText('Experience: not stated')).toBeInTheDocument()
    expect(within(strong).getByText('Location: no')).toBeInTheDocument()
    const weak = screen.getByRole('link', { name: 'Sales Engineer' }).closest('li') as HTMLElement
    expect(within(weak).getByText(/You excluded Acme in your preferences/)).toBeInTheDocument()
    expect(screen.getByText(/update by themselves/)).toBeInTheDocument()
  })

  it('opens a job with a way back to the same filtered list', async () => {
    routeFetch({
      'GET /api/v1/matches': () => jsonResponse(200, buildMatchPage([buildMatch()])),
      'GET /api/v1/jobs/job-1': () => jsonResponse(200, { ...buildJobSummary(), description: 'Text', apply_url: 'https://example.com/1', is_active: true, first_seen_at: '2026-12-20T00:00:00Z', last_seen_at: '2026-12-28T00:00:00Z', closed_at: null }),
      'GET /api/v1/jobs/job-1/match': () => jsonResponse(200, buildJobMatch()),
    })
    render(
      <AuthContext.Provider value={buildAuthValue()}>
        <MemoryRouter initialEntries={['/app/matches?min=50']}>
          <Routes>
            <Route path="/app/matches" element={<MatchesPage />} />
            <Route path="/app/jobs/:jobId" element={<JobDetailPage />} />
          </Routes>
        </MemoryRouter>
      </AuthContext.Provider>,
    )

    await userEvent.click(await screen.findByRole('link', { name: 'Backend Engineer' }))

    expect(await screen.findByRole('link', { name: 'Back to matches' })).toHaveAttribute('href', '/app/matches?min=50')
  })

  it('sends the chosen filters to the API', async () => {
    const fetchMock = routeFetch({ 'GET /api/v1/matches': () => jsonResponse(200, buildMatchPage([buildMatch()])) })
    renderWithAuth(<MatchesPage />, { path: '/app/matches' })
    await screen.findByText('Backend Engineer')
    expect(lastQuery(fetchMock).has('min_score')).toBe(false)

    await userEvent.selectOptions(screen.getByLabelText('Show'), '75')
    await userEvent.click(screen.getByLabelText(/Include jobs that do not fit/))

    await vi.waitFor(() => {
      expect(lastQuery(fetchMock).get('min_score')).toBe('75')
      expect(lastQuery(fetchMock).get('include_ineligible')).toBe('true')
    })
  })

  it('points out missing profile details with links to fill them in', async () => {
    routeFetch({
      'GET /api/v1/matches': () =>
        jsonResponse(200, buildMatchPage([buildMatch()], { missing_inputs: ['DESIRED_TITLES', 'SKILLS'] })),
    })
    renderWithAuth(<MatchesPage />, { path: '/app/matches' })

    const alert = await screen.findByText('Make your matches more accurate')
    const box = alert.closest('[role=status]') as HTMLElement
    expect(within(box).getByRole('link', { name: 'Job preferences' })).toHaveAttribute('href', '/app/preferences')
    expect(within(box).getByRole('link', { name: 'Profile' })).toHaveAttribute('href', '/app/profile')
  })

  it('shows an honest empty state', async () => {
    routeFetch({ 'GET /api/v1/matches': () => jsonResponse(200, buildMatchPage([], { computed_at: null })) })
    renderWithAuth(<MatchesPage />, { path: '/app/matches' })
    expect(await screen.findByText('No matches yet')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Browse all jobs' })).toHaveAttribute('href', '/app/jobs')
  })
})
