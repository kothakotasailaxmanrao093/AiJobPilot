import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { buildAuthValue, buildUser, jsonResponse, renderWithAuth, routeFetch } from '../../../test/testUtils'
import type { JobSummary } from '../types'
import { JobsPage } from './JobsPage'

function job(overrides: Partial<JobSummary> = {}): JobSummary {
  return {
    id: 'job-1',
    title: 'Backend Engineer',
    company_name: 'Acme',
    location: 'Remote - India',
    workplace: 'REMOTE',
    employment_type: 'FULL_TIME',
    department: 'Engineering',
    salary: null,
    posted_at: new Date().toISOString(),
    provider: 'GREENHOUSE',
    added_by_you: false,
    ...overrides,
  }
}

function page(items: JobSummary[]) {
  return { items, total: items.length, page: 1, page_size: 20 }
}

function requestedQuery(fetchMock: ReturnType<typeof routeFetch>): URLSearchParams {
  const [url] = fetchMock.mock.calls.at(-1) as [string]
  return new URL(url, 'http://test').searchParams
}

afterEach(() => vi.useRealTimers())

describe('JobsPage', () => {
  it('lists jobs with their details and links each to its page', async () => {
    routeFetch({ 'GET /api/v1/jobs': () => jsonResponse(200, page([job()])) })
    renderWithAuth(<JobsPage />, { path: '/app/jobs' })

    const link = await screen.findByRole('link', { name: 'Backend Engineer' })
    expect(link).toHaveAttribute('href', '/app/jobs/job-1')
    const card = within(link.closest('li') as HTMLElement)
    expect(card.getByText('Acme')).toBeInTheDocument()
    expect(card.getByText('Remote')).toBeInTheDocument()
    expect(card.getByText('Full-time')).toBeInTheDocument()
    expect(card.getByText('Posted today')).toBeInTheDocument()
  })

  it('sends filters to the API and starts from the URL', async () => {
    const fetchMock = routeFetch({ 'GET /api/v1/jobs': () => jsonResponse(200, page([job()])) })
    renderWithAuth(<JobsPage />, { path: '/app/jobs?q=python&workplace=REMOTE', routePath: '/app/jobs' })

    await screen.findByText('Backend Engineer')
    let query = requestedQuery(fetchMock)
    expect(query.get('q')).toBe('python')
    expect(query.get('workplace')).toBe('REMOTE')
    expect(query.has('hide_excluded_companies')).toBe(false)
    expect(screen.getByLabelText('Search')).toHaveValue('python')

    await userEvent.selectOptions(screen.getByLabelText('Posted'), '7')
    await userEvent.click(screen.getByLabelText(/Hide companies I excluded/))
    await vi.waitFor(() => {
      query = requestedQuery(fetchMock)
      expect(query.get('posted_within_days')).toBe('7')
      expect(query.get('hide_excluded_companies')).toBe('false')
    })
  })

  it('waits for the user to stop typing before searching', async () => {
    const fetchMock = routeFetch({ 'GET /api/v1/jobs': () => jsonResponse(200, page([job()])) })
    renderWithAuth(<JobsPage />, { path: '/app/jobs' })
    await screen.findByText('Backend Engineer')
    const callsBefore = fetchMock.mock.calls.length

    await userEvent.type(screen.getByLabelText('Search'), 'data')
    expect(fetchMock.mock.calls.length).toBe(callsBefore)
    await vi.waitFor(() => expect(requestedQuery(fetchMock).get('q')).toBe('data'))
    expect(fetchMock.mock.calls.length).toBe(callsBefore + 1)
  })

  it('explains an empty list honestly, pointing admins at job sources', async () => {
    routeFetch({ 'GET /api/v1/jobs': () => jsonResponse(200, page([])) })
    renderWithAuth(<JobsPage />, {
      auth: buildAuthValue({ user: buildUser({ role: 'SUPER_ADMIN' }) }),
      path: '/app/jobs',
    })
    expect(await screen.findByText('No jobs yet')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Add a job board' })).toHaveAttribute('href', '/app/admin/job-sources')
  })

  it('tells regular users that an admin adds job boards', async () => {
    routeFetch({ 'GET /api/v1/jobs': () => jsonResponse(200, page([])) })
    renderWithAuth(<JobsPage />, { path: '/app/jobs' })
    expect(await screen.findByText(/once an admin adds company job boards/)).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Add a job board' })).not.toBeInTheDocument()
  })

  it('marks jobs the user added and filters to only those', async () => {
    const fetchMock = routeFetch({
      'GET /api/v1/jobs': () => jsonResponse(200, page([job({ added_by_you: true, provider: null })])),
    })
    renderWithAuth(<JobsPage />, { path: '/app/jobs' })

    const link = await screen.findByRole('link', { name: 'Backend Engineer' })
    expect(within(link.closest('li') as HTMLElement).getByText('Added by you')).toBeInTheDocument()
    expect(requestedQuery(fetchMock).has('added_by_me')).toBe(false)
    await userEvent.click(screen.getByLabelText(/Only jobs I added/))
    await vi.waitFor(() => expect(requestedQuery(fetchMock).get('added_by_me')).toBe('true'))
  })

  it('adds a job by link and opens it', async () => {
    const fetchMock = routeFetch({
      'GET /api/v1/jobs': () => jsonResponse(200, page([])),
      'POST /api/v1/jobs/manual': () =>
        jsonResponse(201, {
          ...job({ id: 'job-9', added_by_you: true, provider: null }),
          description: '',
          apply_url: 'https://www.linkedin.com/jobs/view/1/',
          is_active: true,
          first_seen_at: '2026-12-28T10:00:00Z',
          last_seen_at: '2026-12-28T10:00:00Z',
          closed_at: null,
        }),
    })
    renderWithAuth(<JobsPage />, { path: '/app/jobs', routePath: '/app/jobs/*' })

    await screen.findByText('No jobs yet')
    await userEvent.click(screen.getByRole('button', { name: 'Add a job by link' }))
    const dialog = screen.getByRole('dialog', { name: 'Add a job by link' })
    await userEvent.type(within(dialog).getByLabelText(/Job link/), 'linkedin.com/jobs/view/1')
    await userEvent.type(within(dialog).getByLabelText(/Job title/), 'Backend Engineer')
    await userEvent.type(within(dialog).getByLabelText(/Company/), 'Initech')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Add job' }))

    // A link without https:// is caught before anything is sent.
    expect(await within(dialog).findByText(/starting with https:\/\//)).toBeInTheDocument()
    expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'POST')).toBe(false)

    await userEvent.clear(within(dialog).getByLabelText(/Job link/))
    await userEvent.type(within(dialog).getByLabelText(/Job link/), 'https://www.linkedin.com/jobs/view/1/')
    await userEvent.selectOptions(within(dialog).getByLabelText('Workplace'), 'HYBRID')
    await userEvent.type(within(dialog).getByLabelText(/Job description/), 'Python and MongoDB.')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Add job' }))

    await vi.waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    const post = fetchMock.mock.calls.find(([, init]) => init?.method === 'POST')
    expect(JSON.parse(String(post?.[1]?.body))).toEqual({
      url: 'https://www.linkedin.com/jobs/view/1/',
      title: 'Backend Engineer',
      company_name: 'Initech',
      location: null,
      workplace: 'HYBRID',
      employment_type: null,
      description: 'Python and MongoDB.',
    })
  })

  it('shows the reason when the job was already added', async () => {
    routeFetch({
      'GET /api/v1/jobs': () => jsonResponse(200, page([])),
      'POST /api/v1/jobs/manual': () =>
        jsonResponse(409, {
          error: {
            code: 'conflict',
            message: 'You already added this job (Backend Engineer at Initech).',
            correlation_id: 'c-1',
            details: [],
          },
        }),
    })
    renderWithAuth(<JobsPage />, { path: '/app/jobs' })

    await screen.findByText('No jobs yet')
    await userEvent.click(screen.getByRole('button', { name: 'Add a job by link' }))
    const dialog = screen.getByRole('dialog')
    await userEvent.type(within(dialog).getByLabelText(/Job link/), 'https://www.naukri.com/job-listings-1')
    await userEvent.type(within(dialog).getByLabelText(/Job title/), 'Backend Engineer')
    await userEvent.type(within(dialog).getByLabelText(/Company/), 'Initech')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Add job' }))

    expect(await within(dialog).findByText(/You already added this job/)).toBeInTheDocument()
  })
})
