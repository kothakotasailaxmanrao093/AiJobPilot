import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { jsonResponse, renderWithAuth, routeFetch } from '../../../test/testUtils'
import { buildJobMatch } from '../../matches/testData'
import type { JobDetail } from '../types'
import { JobDetailPage } from './JobDetailPage'

function jobDetail(overrides: Partial<JobDetail> = {}): JobDetail {
  return {
    id: 'job-1',
    title: 'Backend Engineer',
    company_name: 'Acme',
    location: 'Bengaluru',
    workplace: 'UNKNOWN',
    employment_type: null,
    department: null,
    salary: null,
    posted_at: '2026-12-20T10:00:00Z',
    provider: 'LEVER',
    added_by_you: false,
    description: 'Build APIs.\n• Python\n<img src=x onerror=alert(1)>',
    apply_url: 'https://jobs.lever.co/acme/1',
    is_active: true,
    first_seen_at: '2026-12-21T10:00:00Z',
    last_seen_at: '2026-12-28T10:00:00Z',
    closed_at: null,
    ...overrides,
  }
}

function renderJob(job: JobDetail) {
  routeFetch({
    [`GET /api/v1/jobs/${job.id}`]: () => jsonResponse(200, job),
    [`GET /api/v1/jobs/${job.id}/match`]: () => jsonResponse(200, buildJobMatch({ job_id: job.id })),
    'GET /api/v1/applications': () => jsonResponse(200, { items: [], total: 0, page: 1, page_size: 1 }),
  })
  return renderWithAuth(<JobDetailPage />, { path: `/app/jobs/${job.id}`, routePath: '/app/jobs/:jobId' })
}

describe('JobDetailPage', () => {
  it('shows the description as plain text and links out safely to apply', async () => {
    const { container } = renderJob(jobDetail())

    expect(await screen.findByRole('heading', { name: 'Backend Engineer' })).toBeInTheDocument()
    expect(screen.getByText(/<img src=x onerror=alert\(1\)>/)).toBeInTheDocument()
    expect(container.querySelector('img')).toBeNull()
    const apply = screen.getByRole('link', { name: /View on company site/ })
    expect(apply).toHaveAttribute('href', 'https://jobs.lever.co/acme/1')
    expect(apply).toHaveAttribute('target', '_blank')
    expect(apply).toHaveAttribute('rel', 'noopener noreferrer')
    expect(screen.queryByText('Workplace not stated')).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Back to jobs' })).toHaveAttribute('href', '/app/jobs')
  })

  it('explains how well the job fits, factor by factor', async () => {
    renderJob(jobDetail())

    expect(await screen.findByRole('img', { name: 'Match score 82 out of 100: strong fit' })).toBeInTheDocument()
    expect(screen.getByText('Matches your target role "Backend Engineer".')).toBeInTheDocument()
    expect(screen.getByText('Partly · 35% of score')).toBeInTheDocument()
    expect(screen.getByText(/does not say if it is remote/)).toBeInTheDocument()
    expect(screen.getByText('Not in your profile')).toBeInTheDocument()
    expect(screen.getByText('Kubernetes')).toBeInTheDocument()
  })

  it('offers to prepare an application for an open job', async () => {
    renderJob(jobDetail())
    expect(await screen.findByRole('button', { name: 'Prepare application' })).toBeInTheDocument()
  })

  it('marks a closed job and hides the apply link', async () => {
    renderJob(jobDetail({ is_active: false, closed_at: '2026-12-27T10:00:00Z' }))

    expect(await screen.findByText('This job is closed')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /View on company site/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Prepare application' })).not.toBeInTheDocument()
  })

  it('shows the API error when the job does not exist', async () => {
    routeFetch({
      'GET /api/v1/jobs/missing': () =>
        jsonResponse(404, { error: { code: 'NOT_FOUND', message: 'Job not found.', correlation_id: 'c', details: [] } }),
      'GET /api/v1/jobs/missing/match': () =>
        jsonResponse(404, { error: { code: 'NOT_FOUND', message: 'Job not found.', correlation_id: 'c', details: [] } }),
    })
    renderWithAuth(<JobDetailPage />, { path: '/app/jobs/missing', routePath: '/app/jobs/:jobId' })
    expect(await screen.findByText('Job not found.')).toBeInTheDocument()
  })

  it('shows a job the user added by link, and removes it after confirming', async () => {
    const added = jobDetail({ added_by_you: true, provider: null, apply_url: 'https://www.naukri.com/job-1', description: '' })
    const fetchMock = routeFetch({
      [`GET /api/v1/jobs/${added.id}`]: () => jsonResponse(200, added),
      [`GET /api/v1/jobs/${added.id}/match`]: () => jsonResponse(200, buildJobMatch({ job_id: added.id })),
      'GET /api/v1/applications': () => jsonResponse(200, { items: [], total: 0, page: 1, page_size: 1 }),
      [`DELETE /api/v1/jobs/${added.id}`]: () => new Response(null, { status: 204 }),
    })
    renderWithAuth(<JobDetailPage />, { path: `/app/jobs/${added.id}`, routePath: '/app/jobs/:jobId' })

    expect(await screen.findByText('Added by you, by link (only you can see it)')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Open the job link/ })).toHaveAttribute('href', 'https://www.naukri.com/job-1')
    expect(screen.getByText(/You did not add a description/)).toBeInTheDocument()
    expect(screen.queryByText('First seen by JobPilot')).not.toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Remove this job' }))
    await userEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Remove job' }))

    await vi.waitFor(() =>
      expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'DELETE')).toBe(true),
    )
  })

  it('does not offer removal for job board jobs', async () => {
    renderJob(jobDetail())
    await screen.findByText('Lever job board')
    expect(screen.queryByRole('button', { name: 'Remove this job' })).not.toBeInTheDocument()
  })
})
