import type { JobSummary } from '../jobs/types'

/** Mirrors backend `FactorStatus` / `CheckStatus`. UNKNOWN = the posting does not say. */
export type FactorStatus = 'MATCH' | 'PARTIAL' | 'MISS' | 'UNKNOWN'
export type CheckStatus = 'PASS' | 'FAIL' | 'UNKNOWN'
export type MissingInput = 'DESIRED_TITLES' | 'SKILLS' | 'EXPERIENCE' | 'LOCATIONS'

export interface MatchFactor {
  key: 'ROLE' | 'SKILLS' | 'EXPERIENCE' | 'LOCATION'
  label: string
  weight: number
  /** 0..1 */
  score: number
  status: FactorStatus
  reason: string
}

export interface EligibilityCheck {
  key: 'OPEN' | 'COMPANY' | 'WORKPLACE' | 'EMPLOYMENT_TYPE' | 'LOCATION' | 'SALARY'
  label: string
  status: CheckStatus
  reason: string
}

/** Mirrors backend `MatchExplanation`. */
export interface MatchExplanation {
  /** 0..100 */
  score: number
  eligible: boolean
  factors: MatchFactor[]
  checks: EligibilityCheck[]
  matched_skills: string[]
  missing_skills: string[]
}

export interface MatchSummary extends MatchExplanation {
  job: JobSummary
}

/** Mirrors backend `MatchPageResponse`. */
export interface MatchPage {
  items: MatchSummary[]
  total: number
  page: number
  page_size: number
  computed_at: string | null
  is_updating: boolean
  missing_inputs: MissingInput[]
}

/** Mirrors backend `JobMatchResponse`. */
export interface JobMatch extends MatchExplanation {
  job_id: string
  missing_inputs: MissingInput[]
}
