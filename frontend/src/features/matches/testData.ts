/** Builders for match API responses in tests. */
import type { JobSummary } from '../jobs/types'
import type { JobMatch, MatchExplanation, MatchPage, MatchSummary } from './types'

export function buildExplanation(overrides: Partial<MatchExplanation> = {}): MatchExplanation {
  return {
    score: 82,
    eligible: true,
    factors: [
      { key: 'ROLE', label: 'Role', weight: 35, score: 1, status: 'MATCH', reason: 'Matches your target role "Backend Engineer".' },
      { key: 'SKILLS', label: 'Skills', weight: 35, score: 0.5, status: 'PARTIAL', reason: 'You have Python; the posting also mentions Kubernetes.' },
      { key: 'EXPERIENCE', label: 'Experience', weight: 15, score: 0, status: 'UNKNOWN', reason: 'The posting does not state the years of experience needed.' },
      { key: 'LOCATION', label: 'Location', weight: 15, score: 0, status: 'MISS', reason: 'In London, outside your preferred locations.' },
    ],
    checks: [
      { key: 'OPEN', label: 'Still open', status: 'PASS', reason: 'The job is open.' },
      { key: 'WORKPLACE', label: 'Workplace', status: 'UNKNOWN', reason: 'The posting does not say if it is remote; you want remote only.' },
    ],
    matched_skills: ['Python'],
    missing_skills: ['Kubernetes'],
    ...overrides,
  }
}

export function buildJobSummary(overrides: Partial<JobSummary> = {}): JobSummary {
  return {
    id: 'job-1',
    title: 'Backend Engineer',
    company_name: 'Acme',
    location: 'London',
    workplace: 'UNKNOWN',
    employment_type: null,
    department: null,
    salary: null,
    posted_at: null,
    provider: 'GREENHOUSE',
    added_by_you: false,
    ...overrides,
  }
}

export function buildMatch(overrides: Partial<MatchSummary> = {}): MatchSummary {
  return { ...buildExplanation(), job: buildJobSummary(), ...overrides }
}

export function buildMatchPage(items: MatchSummary[], overrides: Partial<MatchPage> = {}): MatchPage {
  return {
    items,
    total: items.length,
    page: 1,
    page_size: 20,
    computed_at: '2026-12-28T10:00:00Z',
    is_updating: false,
    missing_inputs: [],
    ...overrides,
  }
}

export function buildJobMatch(overrides: Partial<JobMatch> = {}): JobMatch {
  return { ...buildExplanation(), job_id: 'job-1', missing_inputs: [], ...overrides }
}
