import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { buildAuthValue, jsonResponse, renderWithAuth, routeFetch } from '../../../test/testUtils'
import { ResumesPage } from './ResumesPage'

const resume = {
  id: 'r1',
  filename: 'Ada CV.pdf',
  kind: 'PDF',
  size_bytes: 20480,
  status: 'PARSED',
  parse_error: null,
  page_count: 1,
  is_default: true,
  created_at: '2026-12-28T10:00:00Z',
}

const detail = {
  ...resume,
  text_preview: 'Ada Lovelace Senior Software Engineer',
  text_length: 37,
  suggestions: {
    phone: '+91 98765 43210',
    linkedin_url: null,
    github_url: 'https://github.com/ada',
    portfolio_url: null,
    skills: ['Python', 'FastAPI'],
  },
}

const emptyProfile = {
  headline: null,
  phone: null,
  location: null,
  linkedin_url: null,
  github_url: null,
  portfolio_url: null,
  summary: null,
  skills: [],
  years_of_experience: null,
  work_authorization: null,
  field_sources: {},
  updated_at: null,
}

function renderPage() {
  return renderWithAuth(<ResumesPage />, { auth: buildAuthValue(), path: '/app/resumes' })
}

describe('ResumesPage', () => {
  it('lists resumes with their default and readability status', async () => {
    routeFetch({
      'GET /api/v1/resumes': () =>
        jsonResponse(200, [
          resume,
          { ...resume, id: 'r2', filename: 'scan.pdf', is_default: false, status: 'PARSE_FAILED', parse_error: 'No text was found.' },
        ]),
    })
    renderPage()

    expect(await screen.findByText('Ada CV.pdf')).toBeInTheDocument()
    expect(screen.getByText('Default')).toBeInTheDocument()
    expect(screen.getByText('Text not readable')).toBeInTheDocument()
    expect(screen.getByText('2 of 10')).toBeInTheDocument()
    const scanRow = screen.getByText('scan.pdf').closest('li') as HTMLElement
    expect(within(scanRow).queryByRole('button', { name: 'Review suggestions' })).not.toBeInTheDocument()
    expect(within(scanRow).getByRole('button', { name: 'Make default' })).toBeInTheDocument()
  })

  it('refuses a non-resume file in the browser without uploading it', async () => {
    const fetchMock = routeFetch({ 'GET /api/v1/resumes': () => jsonResponse(200, []) })
    renderPage()
    await screen.findByText(/No resumes yet/)

    await userEvent.upload(screen.getByTestId('resume-file-input'), new File(['hello'], 'notes.txt'), {
      applyAccept: false,
    })

    expect(await screen.findByText('Upload a PDF (.pdf) or Word (.docx) file.')).toBeInTheDocument()
    expect(fetchMock.mock.calls.every(([, init]) => (init?.method ?? 'GET') === 'GET')).toBe(true)
  })

  it('uploads, opens the review, and adds only the ticked suggestions', async () => {
    let applied: unknown = null
    let listed: unknown[] = []
    routeFetch({
      'GET /api/v1/resumes': () => jsonResponse(200, listed),
      'POST /api/v1/resumes': () => {
        listed = [resume]
        return jsonResponse(201, detail)
      },
      'GET /api/v1/resumes/r1': () => jsonResponse(200, detail),
      'GET /api/v1/profile': () => jsonResponse(200, emptyProfile),
      'POST /api/v1/resumes/r1/suggestions/apply': (init) => {
        applied = JSON.parse(String(init.body))
        return jsonResponse(200, emptyProfile)
      },
    })
    renderPage()
    await screen.findByText(/No resumes yet/)

    await userEvent.upload(
      screen.getByTestId('resume-file-input'),
      new File(['%PDF-1.4'], 'Ada CV.pdf', { type: 'application/pdf' }),
    )

    const dialog = await screen.findByRole('dialog', { name: 'Resume uploaded' })
    expect(await within(dialog).findByText('+91 98765 43210')).toBeInTheDocument()
    expect(within(dialog).getByText('Add Python, FastAPI')).toBeInTheDocument()
    await userEvent.click(within(dialog).getByRole('checkbox', { name: /GitHub/ }))
    await userEvent.click(within(dialog).getByRole('button', { name: 'Add to profile' }))

    expect(applied).toEqual({ fields: ['phone', 'skills'] })
    expect(await screen.findByText('Added 2 items to your profile.')).toBeInTheDocument()
  })
})
