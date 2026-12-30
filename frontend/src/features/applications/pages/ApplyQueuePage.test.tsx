import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { jsonResponse, renderWithAuth, routeFetch } from '../../../test/testUtils'
import { buildApplication } from '../testData'
import { ApplyQueuePage } from './ApplyQueuePage'

const queued = buildApplication()
const approved = buildApplication({
  id: 'app-2',
  status: 'APPROVED',
  job: { title: 'Data Engineer', company_name: 'Globex', location: null, apply_url: 'https://jobs.example.com/2' },
})

function queuePage(items = [queued, approved]) {
  return { items, total: items.length, page: 1, page_size: 50 }
}

describe('ApplyQueuePage', () => {
  it('lists prepared applications with a link to each application form', async () => {
    const fetchMock = routeFetch({ 'GET /api/v1/applications': () => jsonResponse(200, queuePage()) })
    renderWithAuth(<ApplyQueuePage />, { path: '/app/apply' })

    expect(await screen.findByRole('heading', { name: 'Ready to apply (2)' })).toBeInTheDocument()
    const first = screen.getByRole('link', { name: 'Backend Engineer' }).closest('li') as HTMLElement
    const form = within(first).getByRole('link', { name: /Open application form/ })
    expect(form).toHaveAttribute('href', 'https://jobs.example.com/1')
    expect(form).toHaveAttribute('rel', 'noopener noreferrer')
    const [url] = fetchMock.mock.calls[0] as [string]
    expect(new URL(url, 'http://test').searchParams.getAll('status')).toEqual(['PREPARED', 'APPROVED'])
  })

  it('prepares applications for all matches at the chosen score', async () => {
    const fetchMock = routeFetch({
      'GET /api/v1/applications': () => jsonResponse(200, queuePage([])),
      'POST /api/v1/applications/prepare-matches': () =>
        jsonResponse(200, { prepared: [queued, approved], already_prepared: 3, failed: 0 }),
    })
    renderWithAuth(<ApplyQueuePage />, { path: '/app/apply' })

    await screen.findByText('Nothing waiting')
    await userEvent.selectOptions(screen.getByLabelText('Match score'), '80')
    await userEvent.click(screen.getByRole('button', { name: 'Prepare all' }))

    expect(await screen.findByText('Prepared 2 applications. 3 of your matches already had one.')).toBeInTheDocument()
    const post = fetchMock.mock.calls.find(([, init]) => init?.method === 'POST')
    expect(JSON.parse(String(post?.[1]?.body))).toEqual({ min_score: 80, limit: 50 })
  })

  it('shows the answers to paste, with copy buttons', async () => {
    routeFetch({
      'GET /api/v1/applications': () => jsonResponse(200, queuePage([queued])),
      'GET /api/v1/applications/app-1': () => jsonResponse(200, queued),
    })
    renderWithAuth(<ApplyQueuePage />, { path: '/app/apply' })

    await userEvent.click(await screen.findByRole('button', { name: 'Show answers to paste' }))

    expect(await screen.findByText('Ada Lovelace')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Copy full name' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Copy cover letter' })).toBeInTheDocument()
    expect(screen.getByText(/type these on the form: Work authorization/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Hide answers' })).toHaveAttribute('aria-expanded', 'true')
  })

  it('records "I have applied" only when the user says so', async () => {
    let applied = false
    const fetchMock = routeFetch({
      'GET /api/v1/applications': () => jsonResponse(200, queuePage(applied ? [approved] : [queued, approved])),
      'POST /api/v1/applications/app-1/approve': () => jsonResponse(200, { ...queued, status: 'APPROVED' }),
      'POST /api/v1/applications/app-1/submitted': () => {
        applied = true
        return jsonResponse(200, { ...queued, status: 'SUBMITTED' })
      },
    })
    renderWithAuth(<ApplyQueuePage />, { path: '/app/apply' })

    const first = (await screen.findByRole('link', { name: 'Backend Engineer' })).closest('li') as HTMLElement
    expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'POST')).toBe(false)
    await userEvent.click(within(first).getByRole('button', { name: "I've applied" }))

    expect(await screen.findByText('Marked as applied: Backend Engineer at Acme.')).toBeInTheDocument()
    const posts = fetchMock.mock.calls.filter(([, init]) => init?.method === 'POST').map(([url]) => url)
    expect(posts).toEqual(['/api/v1/applications/app-1/approve', '/api/v1/applications/app-1/submitted'])
    await vi.waitFor(() => expect(screen.queryByRole('link', { name: 'Backend Engineer' })).not.toBeInTheDocument())
  })
})
