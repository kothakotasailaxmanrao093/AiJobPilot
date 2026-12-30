import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { jsonResponse, renderWithAuth, routeFetch } from '../../../test/testUtils'
import { buildApplication } from '../testData'
import { ApplicationsPage } from './ApplicationsPage'

describe('ApplicationsPage', () => {
  it('lists applications to do by default and switches groups', async () => {
    const fetchMock = routeFetch({
      'GET /api/v1/applications': () =>
        jsonResponse(200, { items: [buildApplication({ origin: 'AUTOMATION' })], total: 1, page: 1, page_size: 20 }),
    })
    renderWithAuth(<ApplicationsPage />, { path: '/app/applications' })

    const link = await screen.findByRole('link', { name: 'Backend Engineer' })
    expect(link).toHaveAttribute('href', '/app/applications/app-1')
    expect(screen.getByText('Draft')).toBeInTheDocument()
    expect(screen.getByText(/prepared by automation/)).toBeInTheDocument()
    const firstUrl = new URL(String(fetchMock.mock.calls[0][0]), 'http://test')
    expect(firstUrl.searchParams.getAll('status')).toEqual(['PREPARED', 'APPROVED'])

    await userEvent.click(screen.getByRole('button', { name: 'Applied' }))
    await vi.waitFor(() => {
      const url = new URL(String(fetchMock.mock.calls.at(-1)?.[0]), 'http://test')
      expect(url.searchParams.getAll('status')).toEqual(['SUBMITTED', 'INTERVIEWING', 'OFFER'])
    })
    expect(screen.getByRole('button', { name: 'Applied' })).toHaveAttribute('aria-pressed', 'true')
  })
})
