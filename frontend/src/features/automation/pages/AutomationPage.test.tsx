import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { jsonResponse, renderWithAuth, routeFetch } from '../../../test/testUtils'
import type { AutomationSettings } from '../api/automationApi'
import { AutomationPage } from './AutomationPage'

const DEFAULTS: AutomationSettings = {
  enabled: false,
  min_score: 80,
  daily_limit: 3,
  min_score_floor: 50,
  daily_limit_cap: 50,
  updated_at: null,
}

describe('AutomationPage', () => {
  it('turns automation on with the chosen rules', async () => {
    const sent: unknown[] = []
    routeFetch({
      'GET /api/v1/automation/settings': () => jsonResponse(200, DEFAULTS),
      'PUT /api/v1/automation/settings': (init) => {
        const body = JSON.parse(String(init.body))
        sent.push(body)
        return jsonResponse(200, { ...DEFAULTS, ...body, updated_at: '2026-12-28T10:00:00Z' })
      },
    })
    renderWithAuth(<AutomationPage />, { path: '/app/automation' })

    await userEvent.click(await screen.findByLabelText(/Prepare applications for me every day/))
    const limit = screen.getByLabelText('Drafts per day')
    await userEvent.clear(limit)
    await userEvent.type(limit, '2')
    await userEvent.click(screen.getByRole('button', { name: 'Save rules' }))

    expect(await screen.findByText('Saved. Automation is on.')).toBeInTheDocument()
    expect(sent).toEqual([{ enabled: true, min_score: 80, daily_limit: 2 }])
    expect(screen.getByText(/Nothing is sent to any employer/)).toBeInTheDocument()
  })

  it('keeps the limits the server enforces', async () => {
    routeFetch({ 'GET /api/v1/automation/settings': () => jsonResponse(200, DEFAULTS) })
    renderWithAuth(<AutomationPage />, { path: '/app/automation' })

    const limit = await screen.findByLabelText('Drafts per day')
    await userEvent.clear(limit)
    await userEvent.type(limit, '75')
    const score = screen.getByLabelText('Minimum match score')
    await userEvent.clear(score)
    await userEvent.type(score, '20')
    await userEvent.click(screen.getByRole('button', { name: 'Save rules' }))

    expect(await screen.findByText('Enter a whole number from 1 to 50.')).toBeInTheDocument()
    expect(screen.getByText('Enter a whole number from 50 to 100.')).toBeInTheDocument()
  })
})
