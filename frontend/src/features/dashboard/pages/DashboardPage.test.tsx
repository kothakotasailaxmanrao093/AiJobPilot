import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { jsonResponse, renderWithAuth, routeFetch } from '../../../test/testUtils'
import { buildMatchPage } from '../../matches/testData'
import type { DashboardSummary } from '../api/dashboardApi'
import { DashboardPage } from './DashboardPage'

const WEEKS = ['2026-11-02', '2026-11-09', '2026-11-16', '2026-11-23', '2026-11-30', '2026-12-07', '2026-12-14', '2026-12-21']

function buildSummary(overrides: Partial<DashboardSummary> = {}): DashboardSummary {
  return {
    applications_by_status: {
      PREPARED: 2,
      APPROVED: 1,
      SUBMITTED: 3,
      INTERVIEWING: 1,
      OFFER: 0,
      REJECTED: 1,
      WITHDRAWN: 0,
    },
    applications_to_do: 3,
    applied_total: 5,
    applied_last_30_days: 4,
    response_rate: 0.4,
    submitted_per_week: WEEKS.map((week_start, index) => ({ week_start, submitted: index === 7 ? 2 : 0 })),
    eligible_matches: 40,
    strong_matches: 6,
    strong_score: 75,
    best_match_score: 88,
    listed_jobs: 560,
    ...overrides,
  }
}

function renderDashboard(summary: DashboardSummary) {
  routeFetch({
    'GET /api/v1/profile/onboarding-status': () =>
      jsonResponse(200, { has_profile_basics: true, experience_count: 1, resume_count: 1, has_preferences: true }),
    'GET /api/v1/jobs': () => jsonResponse(200, { items: [], total: 560, page: 1, page_size: 1 }),
    'GET /api/v1/matches': () => jsonResponse(200, buildMatchPage([])),
    'GET /api/v1/dashboard/summary': () => jsonResponse(200, summary),
    'GET /api/v1/automation/settings': () =>
      jsonResponse(200, {
        enabled: true,
        min_score: 80,
        daily_limit: 3,
        min_score_floor: 50,
        daily_limit_cap: 50,
        updated_at: null,
      }),
  })
  renderWithAuth(<DashboardPage />, { path: '/app' })
}

describe('DashboardPage numbers', () => {
  it('shows the real application numbers as tiles', async () => {
    renderDashboard(buildSummary())
    const toDo = (await screen.findByText('To do')).closest('li') as HTMLElement
    expect(within(toDo).getByText('3')).toBeInTheDocument()
    const rate = screen.getByText('Response rate').closest('li') as HTMLElement
    expect(within(rate).getByText('40%')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Score 75 or more' })).toHaveAttribute('href', '/app/matches?min=75')
    expect(await screen.findByText(/On: up to 3 drafts a day/)).toBeInTheDocument()
  })

  it('labels every week of the chart and offers the numbers as a table', async () => {
    renderDashboard(buildSummary())
    const weeks = await screen.findAllByRole('listitem', { name: /^Week of/ })
    expect(weeks).toHaveLength(8)
    expect(weeks[7]).toHaveAccessibleName(/2 applications$/)
    expect(weeks[0]).toHaveAccessibleName(/0 applications$/)

    await userEvent.click(screen.getByRole('button', { name: 'Show table' }))
    const table = screen.getByRole('table')
    expect(within(table).getAllByRole('row')).toHaveLength(9)
  })

  it('does not invent a response rate before anything is applied for', async () => {
    renderDashboard(buildSummary({ applied_total: 0, applied_last_30_days: 0, response_rate: null }))
    expect(await screen.findByText('Nothing applied for yet')).toBeInTheDocument()
  })
})
