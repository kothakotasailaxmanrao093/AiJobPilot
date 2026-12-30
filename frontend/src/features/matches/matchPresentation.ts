/** Wording and tones shared by match screens. */
import type { Tone } from '../../components/ui/Feedback'
import type { CheckStatus, FactorStatus, MissingInput } from './types'

/** Score bands: 75+ strong, 50+ fair, below that weak. */
export function scoreTone(score: number): Tone {
  if (score >= 75) return 'success'
  if (score >= 50) return 'info'
  return 'neutral'
}

export function scoreLabel(score: number): string {
  if (score >= 75) return 'Strong fit'
  if (score >= 50) return 'Fair fit'
  return 'Weak fit'
}

export const FACTOR_STATUS_TEXT: Record<FactorStatus, string> = {
  MATCH: 'Matches',
  PARTIAL: 'Partly',
  MISS: 'Does not match',
  UNKNOWN: 'Not stated',
}

export const CHECK_STATUS_TEXT: Record<CheckStatus, string> = {
  PASS: 'OK',
  FAIL: 'Does not fit',
  UNKNOWN: 'Not stated',
}

/** What to fill in to improve matching, and where. */
export const MISSING_INPUT_HINTS: Record<MissingInput, { text: string; link: string; linkText: string }> = {
  DESIRED_TITLES: { text: 'the job titles you want', link: '/app/preferences', linkText: 'Job preferences' },
  SKILLS: { text: 'your skills', link: '/app/profile', linkText: 'Profile' },
  EXPERIENCE: { text: 'your work experience', link: '/app/profile', linkText: 'Profile' },
  LOCATIONS: { text: 'where you want to work', link: '/app/preferences', linkText: 'Job preferences' },
}
