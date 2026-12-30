import { screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { buildAuthValue, buildUser, jsonResponse, renderWithAuth, routeFetch } from '../../../test/testUtils'
import type { AutomationRun, SystemStatus } from '../api/systemApi'
import { AdminSystemPage } from './AdminSystemPage'

const RUN: AutomationRun = {
  id: 'run-1',
  run_type: 'JOB_SYNC',
  user_id: null,
  user_email: null,
  local_date: '2026-12-28',
  status: 'FAILED',
  started_at: new Date().toISOString(),
  finished_at: new Date().toISOString(),
  count: 1,
  detail: '1 of 2 job boards synced. Failed: Acme.',
}

function renderPage(status: Partial<SystemStatus>) {
  routeFetch({
    'GET /api/v1/admin/system/status': () =>
      jsonResponse(200, {
        cron_configured: true,
        job_sources_by_health: { HEALTHY: 1, FAILING: 1, NEVER_SYNCED: 0, DISABLED: 0 },
        last_job_sync_at: RUN.finished_at,
        listed_jobs: 560,
        latest_runs: [RUN],
        failed_runs_last_7_days: 1,
        ...status,
      }),
    'GET /api/v1/admin/automation-runs': () => jsonResponse(200, { items: [RUN], total: 1, page: 1, page_size: 20 }),
  })
  renderWithAuth(<AdminSystemPage />, {
    path: '/app/admin/system',
    auth: buildAuthValue({ user: buildUser({ role: 'SUPER_ADMIN' }) }),
  })
}

describe('AdminSystemPage', () => {
  it('shows board health and the recent runs', async () => {
    renderPage({})
    expect(await screen.findByText('1 failing, 0 never synced, 0 turned off')).toBeInTheDocument()
    expect(await screen.findByText('1 of 2 job boards synced. Failed: Acme.')).toBeInTheDocument()
    expect(screen.getByText('Failed')).toBeInTheDocument()
    expect(screen.queryByText('The daily schedule is not set up')).not.toBeInTheDocument()
  })

  it('says when the schedule is not configured', async () => {
    renderPage({ cron_configured: false, latest_runs: [] })
    expect(await screen.findByText('The daily schedule is not set up')).toBeInTheDocument()
  })
})
