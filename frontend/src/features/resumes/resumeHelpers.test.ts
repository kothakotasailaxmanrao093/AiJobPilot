import { describe, expect, it } from 'vitest'
import type { Profile } from '../profile/types'
import { buildSuggestionRows, findFileProblem, formatFileSize } from './resumeHelpers'
import type { ResumeDetail } from './types'

function file(name: string, size: number): File {
  const blob = new File(['x'], name)
  Object.defineProperty(blob, 'size', { value: size })
  return blob
}

const emptyProfile: Profile = {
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

function resumeWith(suggestions: Partial<ResumeDetail['suggestions']>): ResumeDetail {
  return {
    id: 'r1',
    filename: 'cv.pdf',
    kind: 'PDF',
    size_bytes: 1000,
    status: 'PARSED',
    parse_error: null,
    page_count: 1,
    is_default: true,
    created_at: '2026-12-28T10:00:00Z',
    text_preview: '',
    text_length: 0,
    suggestions: { phone: null, linkedin_url: null, github_url: null, portfolio_url: null, skills: [], ...suggestions },
  }
}

describe('findFileProblem', () => {
  it('accepts PDF and DOCX within the limits', () => {
    expect(findFileProblem(file('CV.PDF', 1000), 0)).toBeNull()
    expect(findFileProblem(file('cv.docx', 1000), 9)).toBeNull()
  })

  it('rejects other types, empty and oversized files, and a full library', () => {
    expect(findFileProblem(file('cv.txt', 1000), 0)).toMatch(/PDF/)
    expect(findFileProblem(file('cv.pdf', 0), 0)).toMatch(/empty/)
    expect(findFileProblem(file('cv.pdf', 5 * 1024 * 1024 + 1), 0)).toMatch(/5 MB/)
    expect(findFileProblem(file('cv.pdf', 1000), 10)).toMatch(/at most 10/)
  })
})

describe('buildSuggestionRows', () => {
  it('lists only what was found and marks what would change nothing', () => {
    const profile = { ...emptyProfile, phone: '+91 1', github_url: 'https://github.com/ada', skills: ['python'] }
    const rows = buildSuggestionRows(
      resumeWith({ phone: '+91 2', github_url: 'https://github.com/ada', skills: ['Python', 'React'] }),
      profile,
    )

    expect(rows.map((row) => [row.field, row.isRedundant])).toEqual([
      ['phone', false],
      ['github_url', true],
      ['skills', false],
    ])
    expect(rows[0].current).toBe('+91 1')
    expect(rows[2].value).toBe('Add React')
  })

  it('marks skills redundant when the profile already has them all', () => {
    const rows = buildSuggestionRows(resumeWith({ skills: ['Python'] }), { ...emptyProfile, skills: ['PYTHON'] })

    expect(rows).toEqual([expect.objectContaining({ field: 'skills', isRedundant: true })])
  })
})

it('formats file sizes for people', () => {
  expect(formatFileSize(500)).toBe('500 B')
  expect(formatFileSize(2048)).toBe('2 KB')
  expect(formatFileSize(1.5 * 1024 * 1024)).toBe('1.5 MB')
})
