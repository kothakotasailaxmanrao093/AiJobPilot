/** Pure helpers for the resumes screens (kept out of components so they are easy to test). */
import type { Profile } from '../profile/types'
import { RESUME_MAX_BYTES, RESUME_MAX_COUNT } from './api/resumesApi'
import type { ResumeDetail, SuggestionField } from './types'

export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

/** Checks the browser can make before uploading; the server checks again. */
export function findFileProblem(file: File, existingCount: number): string | null {
  if (existingCount >= RESUME_MAX_COUNT) {
    return `You can keep at most ${RESUME_MAX_COUNT} resumes. Delete one to upload another.`
  }
  if (!/\.(pdf|docx)$/i.test(file.name)) return 'Upload a PDF (.pdf) or Word (.docx) file.'
  if (file.size === 0) return 'The file is empty.'
  if (file.size > RESUME_MAX_BYTES) return `The file is larger than ${RESUME_MAX_BYTES / (1024 * 1024)} MB.`
  return null
}

export const SUGGESTION_LABELS: Record<SuggestionField, string> = {
  phone: 'Phone',
  linkedin_url: 'LinkedIn',
  github_url: 'GitHub',
  portfolio_url: 'Portfolio or website',
  skills: 'Skills',
}

export interface SuggestionRow {
  field: SuggestionField
  value: string
  current: string | null
  /** Accepting would change nothing (same value, or no new skills). */
  isRedundant: boolean
}

export function buildSuggestionRows(resume: ResumeDetail, profile: Profile): SuggestionRow[] {
  const rows: SuggestionRow[] = []
  for (const field of ['phone', 'linkedin_url', 'github_url', 'portfolio_url'] as const) {
    const value = resume.suggestions[field]
    if (!value) continue
    const current = profile[field]
    rows.push({ field, value, current, isRedundant: current === value })
  }
  if (resume.suggestions.skills.length > 0) {
    const known = new Set(profile.skills.map((skill) => skill.toLowerCase()))
    const newSkills = resume.suggestions.skills.filter((skill) => !known.has(skill.toLowerCase()))
    rows.push({
      field: 'skills',
      value: newSkills.length > 0 ? `Add ${newSkills.join(', ')}` : 'No new skills',
      current: profile.skills.length > 0 ? `${profile.skills.length} skills in your profile` : null,
      isRedundant: newSkills.length === 0,
    })
  }
  return rows
}
