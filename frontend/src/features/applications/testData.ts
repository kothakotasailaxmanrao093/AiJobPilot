/** Builders for application API responses in tests. */
import type { Application } from './types'

export function buildApplication(overrides: Partial<Application> = {}): Application {
  return {
    id: 'app-1',
    job_id: 'job-1',
    status: 'PREPARED',
    origin: 'USER',
    job: { title: 'Backend Engineer', company_name: 'Acme', location: 'Bengaluru', apply_url: 'https://jobs.example.com/1' },
    match_score: 82,
    created_at: '2026-12-28T10:00:00Z',
    updated_at: '2026-12-28T10:00:00Z',
    submitted_at: null,
    resume_id: 'r1',
    resume_filename: 'cv.pdf',
    cover_letter: 'Dear Acme hiring team,\n\nDraft.',
    answers: [
      { key: 'full_name', label: 'Full name', value: 'Ada Lovelace' },
      { key: 'work_authorization', label: 'Work authorization', value: null },
    ],
    notes: '',
    approved_at: null,
    closed_at: null,
    allowed_next: ['APPROVED', 'WITHDRAWN'],
    ...overrides,
  }
}
