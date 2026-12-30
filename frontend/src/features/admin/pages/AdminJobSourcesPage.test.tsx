import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { buildAuthValue, buildUser, jsonResponse, renderWithAuth, routeFetch } from '../../../test/testUtils'
import type { JobSource } from '../api/adminApi'
import { AdminJobSourcesPage } from './AdminJobSourcesPage'

const admin = buildUser({ id: 'admin-1', role: 'SUPER_ADMIN' })
const NO_SUGGESTIONS = {
  'GET /api/v1/admin/job-sources/suggestions': () => jsonResponse(200, []),
  'GET /api/v1/admin/job-sources/feeds': () => jsonResponse(200, []),
}

function source(overrides: Partial<JobSource> = {}, sync: Partial<JobSource['sync']> = {}): JobSource {
  return {
    id: 'src-1',
    provider: 'GREENHOUSE',
    board_token: 'acme',
    company_name: 'Acme',
    is_enabled: true,
    health: 'HEALTHY',
    board_url: 'https://job-boards.greenhouse.io/acme',
    created_at: '2026-12-28T10:00:00Z',
    sync: {
      status: 'IDLE',
      last_started_at: '2026-12-28T10:00:00Z',
      last_finished_at: '2026-12-28T10:00:05Z',
      last_success_at: '2026-12-28T10:00:05Z',
      last_error: null,
      consecutive_failures: 0,
      jobs_active: 42,
      jobs_added_last_run: 42,
      jobs_closed_last_run: 0,
      ...sync,
    },
    ...overrides,
  }
}

function renderPage() {
  return renderWithAuth(<AdminJobSourcesPage />, { auth: buildAuthValue({ user: admin }), path: '/app/admin/job-sources' })
}

describe('AdminJobSourcesPage', () => {
  it('shows each board with its health, job count and last error', async () => {
    routeFetch({
      ...NO_SUGGESTIONS,
      'GET /api/v1/admin/job-sources': () =>
        jsonResponse(200, [
          source(),
          source(
            { id: 'src-2', company_name: 'Globex', board_token: 'globex', provider: 'LEVER', health: 'FAILING' },
            { last_error: 'Lever did not answer in time.', consecutive_failures: 3, jobs_active: 7 },
          ),
        ]),
    })
    renderPage()

    const healthyRow = (await screen.findByText('Acme')).closest('tr') as HTMLElement
    expect(within(healthyRow).getByText('Healthy')).toBeInTheDocument()
    expect(within(healthyRow).getByText('42')).toBeInTheDocument()
    const failingRow = screen.getByText('Globex').closest('tr') as HTMLElement
    expect(within(failingRow).getByText('Failing')).toBeInTheDocument()
    expect(within(failingRow).getByText(/Lever did not answer in time\. \(failed 3 times in a row\)/)).toBeInTheDocument()
  })

  it('adds a board from a pasted link and reports what the first sync found', async () => {
    let added = false
    const fetchMock = routeFetch({
      ...NO_SUGGESTIONS,
      'GET /api/v1/admin/job-sources': () => jsonResponse(200, added ? [source()] : []),
      'POST /api/v1/admin/job-sources': () => {
        added = true
        return jsonResponse(201, { source: source(), succeeded: true, added: 42, closed: 0, seen: 42, error: null })
      },
    })
    renderPage()

    await screen.findByText('No job boards yet')
    await userEvent.click(screen.getAllByRole('button', { name: 'Add job board' })[0])
    const dialog = screen.getByRole('dialog')
    await userEvent.type(within(dialog).getByLabelText('Board name or URL'), 'https://job-boards.greenhouse.io/Acme/jobs/1')
    await userEvent.type(within(dialog).getByLabelText('Company name'), 'Acme')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Add and sync' }))

    expect(await screen.findByText('Acme: 42 open jobs (42 new, 0 closed).')).toBeInTheDocument()
    const postCall = fetchMock.mock.calls.find(([, init]) => init?.method === 'POST') as [string, RequestInit]
    expect(JSON.parse(String(postCall[1].body))).toEqual({
      provider: 'GREENHOUSE',
      board_token: 'acme',
      company_name: 'Acme',
    })
  })

  it('shows "board not found" next to the board field', async () => {
    routeFetch({
      ...NO_SUGGESTIONS,
      'GET /api/v1/admin/job-sources': () => jsonResponse(200, []),
      'POST /api/v1/admin/job-sources': () =>
        jsonResponse(422, {
          error: {
            code: 'VALIDATION_ERROR',
            message: 'Please correct the highlighted fields.',
            correlation_id: 'c',
            details: [{ field: 'board_token', message: 'No Greenhouse job board named "acmee" was found.' }],
          },
        }),
    })
    renderPage()

    await screen.findByText('No job boards yet')
    await userEvent.click(screen.getAllByRole('button', { name: 'Add job board' })[0])
    const dialog = screen.getByRole('dialog')
    await userEvent.type(within(dialog).getByLabelText('Board name or URL'), 'acmee')
    await userEvent.type(within(dialog).getByLabelText('Company name'), 'Acme')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Add and sync' }))

    expect(await within(dialog).findByText(/No Greenhouse job board named "acmee"/)).toBeInTheDocument()
    expect(screen.getByRole('dialog')).toBeInTheDocument()
  })

  it('asks for confirmation before removing a board and its jobs', async () => {
    let deleted = false
    const fetchMock = routeFetch({
      ...NO_SUGGESTIONS,
      'GET /api/v1/admin/job-sources': () => jsonResponse(200, deleted ? [] : [source()]),
      'DELETE /api/v1/admin/job-sources/src-1': () => {
        deleted = true
        return new Response(null, { status: 204 })
      },
    })
    renderPage()

    await userEvent.click(await screen.findByRole('button', { name: 'Remove' }))
    const dialog = screen.getByRole('dialog')
    expect(within(dialog).getByText(/removes Acme and all 42 of its jobs/)).toBeInTheDocument()
    expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'DELETE')).toBe(false)

    await userEvent.click(within(dialog).getByRole('button', { name: 'Remove board' }))
    expect(await screen.findByText('Acme and its jobs were removed.')).toBeInTheDocument()
  })

  it('offers every supported provider with a matching example link', async () => {
    routeFetch({ ...NO_SUGGESTIONS, 'GET /api/v1/admin/job-sources': () => jsonResponse(200, []) })
    renderPage()

    await screen.findByText('No job boards yet')
    await userEvent.click(screen.getAllByRole('button', { name: 'Add job board' })[0])
    const dialog = screen.getByRole('dialog')
    const providers = within(dialog).getByLabelText('Job board provider')
    expect(within(providers).getAllByRole('option').map((option) => option.textContent)).toEqual([
      'Greenhouse',
      'Lever',
      'Ashby',
      'Workable',
      'SmartRecruiters',
      'Recruitee',
    ])
    await userEvent.selectOptions(providers, 'RECRUITEE')
    expect(within(dialog).getByText(/acme\.recruitee\.com/)).toBeInTheDocument()
  })

  it('adds a company from the starter list in one click', async () => {
    let added = false
    const suggestion = {
      provider: 'ASHBY',
      board_token: 'sarvam',
      company_name: 'Sarvam AI',
      group: 'INDIA',
      board_url: 'https://jobs.ashbyhq.com/sarvam',
    }
    const ashbySource = source({
      provider: 'ASHBY',
      board_token: 'sarvam',
      company_name: 'Sarvam AI',
      board_url: 'https://jobs.ashbyhq.com/sarvam',
    })
    const fetchMock = routeFetch({
      ...NO_SUGGESTIONS,
      'GET /api/v1/admin/job-sources': () => jsonResponse(200, added ? [ashbySource] : []),
      'GET /api/v1/admin/job-sources/suggestions': () => jsonResponse(200, added ? [] : [suggestion]),
      'POST /api/v1/admin/job-sources': () => {
        added = true
        return jsonResponse(201, { source: ashbySource, succeeded: true, added: 50, closed: 0, seen: 50, error: null })
      },
    })
    renderPage()

    expect(await screen.findByRole('heading', { name: 'Popular companies' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'sarvam' })).toHaveAttribute('href', 'https://jobs.ashbyhq.com/sarvam')
    await userEvent.click(screen.getByRole('button', { name: 'Add Sarvam AI' }))

    expect(await screen.findByText('Sarvam AI: 42 open jobs (50 new, 0 closed).')).toBeInTheDocument()
    const post = fetchMock.mock.calls.find(([, init]) => init?.method === 'POST')
    expect(JSON.parse(String(post?.[1]?.body))).toEqual({
      provider: 'ASHBY',
      board_token: 'sarvam',
      company_name: 'Sarvam AI',
    })
    await screen.findByText('Sarvam AI', { selector: 'td *' })
    expect(screen.queryByRole('heading', { name: 'Popular companies' })).not.toBeInTheDocument()
  })

  it('adds every popular company in the background and filters the list', async () => {
    const boards = [
      { provider: 'SMARTRECRUITERS', board_token: 'swiggy', company_name: 'Swiggy', group: 'INDIA', board_url: 'https://careers.smartrecruiters.com/swiggy' },
      { provider: 'ASHBY', board_token: 'openai', company_name: 'OpenAI', group: 'AI', board_url: 'https://jobs.ashbyhq.com/openai' },
      { provider: 'GREENHOUSE', board_token: 'stripe', company_name: 'Stripe', group: 'GLOBAL', board_url: 'https://job-boards.greenhouse.io/stripe' },
    ]
    const fetchMock = routeFetch({
      ...NO_SUGGESTIONS,
      'GET /api/v1/admin/job-sources': () => jsonResponse(200, []),
      'GET /api/v1/admin/job-sources/suggestions': () => jsonResponse(200, boards),
      'POST /api/v1/admin/job-sources/suggestions/add-all': () => jsonResponse(202, { status: 'started', count: 3 }),
    })
    renderPage()

    expect(await screen.findByRole('heading', { name: 'Based in India or hiring a lot there (1)' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'AI companies (1)' })).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Find a company'), 'swig')
    expect(screen.getByText('Swiggy')).toBeInTheDocument()
    expect(screen.queryByText('Stripe')).not.toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Add all 3' }))

    expect(await screen.findByText('Adding every company in the background')).toBeInTheDocument()
    expect(fetchMock.mock.calls.some(([url, init]) => init?.method === 'POST' && String(url).endsWith('/add-all'))).toBe(true)
    expect(screen.getByRole('button', { name: 'Add all 3' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Add Swiggy' })).toBeDisabled()
  })

  it('explains how to turn on the Adzuna search feed', async () => {
    routeFetch({
      ...NO_SUGGESTIONS,
      'GET /api/v1/admin/job-sources': () => jsonResponse(200, []),
      'GET /api/v1/admin/job-sources/feeds': () =>
        jsonResponse(200, [{ provider: 'ADZUNA', name: 'Adzuna job search', country: 'in', configured: false, source_id: null }]),
    })
    renderPage()

    expect(await screen.findByText('Needs a key')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'developer.adzuna.com' })).toHaveAttribute('href', 'https://developer.adzuna.com/')
    expect(screen.queryByRole('button', { name: 'Turn on' })).not.toBeInTheDocument()
  })
})
