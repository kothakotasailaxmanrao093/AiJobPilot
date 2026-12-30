import { describe, expect, it } from 'vitest'
import { extractBoardToken } from '../admin/jobSourceHelpers'
import { formatPostedAgo, formatSalary, isWebAddress } from './jobFormatting'

const NOW = new Date('2026-12-28T12:00:00Z').getTime()

describe('formatPostedAgo', () => {
  it('describes recent posts relative to now', () => {
    expect(formatPostedAgo('2026-12-28T08:00:00Z', NOW)).toBe('Posted today')
    expect(formatPostedAgo('2026-12-27T08:00:00Z', NOW)).toBe('Posted yesterday')
    expect(formatPostedAgo('2026-12-23T08:00:00Z', NOW)).toBe('Posted 5 days ago')
    expect(formatPostedAgo('2026-12-07T08:00:00Z', NOW)).toBe('Posted 3 weeks ago')
  })

  it('says so when the board gave no date', () => {
    expect(formatPostedAgo(null, NOW)).toBe('Date not given')
  })
})

describe('formatSalary', () => {
  it('formats a published range with its interval', () => {
    const text = formatSalary({ minimum: 100000, maximum: 150000, currency: 'USD', interval: 'per-year-salary' })
    // Digit grouping follows the browser locale (1,00,000 in India, 100,000 in the US).
    expect(text).toMatch(/^\$1,?00,000 – \$1,?50,000 per year$/)
  })

  it('returns null when the board published no amounts', () => {
    expect(formatSalary(null)).toBeNull()
    expect(formatSalary({ minimum: null, maximum: null, currency: 'USD', interval: null })).toBeNull()
  })

  it('does not crash on an unknown currency code', () => {
    expect(formatSalary({ minimum: 5000, maximum: null, currency: 'ZZZZ', interval: 'per-month-salary' })).toBe(
      '5,000 ZZZZ per month',
    )
  })
})

describe('extractBoardToken', () => {
  it('accepts a bare board name or a pasted board link', () => {
    expect(extractBoardToken('  Acme ')).toBe('acme')
    expect(extractBoardToken('https://job-boards.greenhouse.io/acme/jobs/123')).toBe('acme')
    expect(extractBoardToken('boards.greenhouse.io/acme?gh_src=x')).toBe('acme')
    expect(extractBoardToken('https://jobs.lever.co/acme-labs/abc-123')).toBe('acme-labs')
  })

  it('reads the board name from every provider\'s careers links', () => {
    expect(extractBoardToken('https://jobs.ashbyhq.com/Sarvam/1b2c')).toBe('sarvam')
    expect(extractBoardToken('https://apply.workable.com/huggingface/j/81B46579FE/')).toBe('huggingface')
    expect(extractBoardToken('https://careers.smartrecruiters.com/Freshworks')).toBe('freshworks')
    expect(extractBoardToken('jobs.smartrecruiters.com/Wise/744000169103879-role')).toBe('wise')
    expect(extractBoardToken('https://bunq.recruitee.com/o/branch-manager')).toBe('bunq')
    expect(extractBoardToken('bunq.recruitee.com')).toBe('bunq')
  })
})

describe('isWebAddress', () => {
  it('accepts only full http(s) links', () => {
    expect(isWebAddress(' https://www.linkedin.com/jobs/view/1/ ')).toBe(true)
    expect(isWebAddress('http://example.com/job')).toBe(true)
    expect(isWebAddress('linkedin.com/jobs/view/1')).toBe(false)
    expect(isWebAddress('javascript:alert(1)')).toBe(false)
    expect(isWebAddress('ftp://example.com/job')).toBe(false)
  })
})
