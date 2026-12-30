/** Mirrors backend `FieldSource`. */
export type FieldSource = 'USER' | 'RESUME_EXTRACTION'

/** Mirrors backend `FieldProvenance`: where a profile value came from and when it was confirmed. */
export interface FieldProvenance {
  source: FieldSource
  resume_id: string | null
  verified_at: string
}

/** The editable profile fields (mirrors backend `UpdateProfileRequest`). */
export interface ProfileFields {
  headline: string | null
  phone: string | null
  location: string | null
  linkedin_url: string | null
  github_url: string | null
  portfolio_url: string | null
  summary: string | null
  skills: string[]
  years_of_experience: number | null
  work_authorization: string | null
}

export type ProfileFieldName = keyof ProfileFields

/** Mirrors backend `ProfileResponse`. */
export interface Profile extends ProfileFields {
  field_sources: Partial<Record<ProfileFieldName, FieldProvenance>>
  updated_at: string | null
}

/** Mirrors backend `ExperienceRequest`. Months are "YYYY-MM"; no end month means a current role. */
export interface ExperienceInput {
  title: string
  company: string
  location: string | null
  start_month: string
  end_month: string | null
  description: string | null
}

/** Mirrors backend `ExperienceResponse`. */
export interface Experience extends ExperienceInput {
  id: string
  source: FieldSource
  verified_at: string
  updated_at: string
}

/** Mirrors backend `OnboardingStatusResponse`. */
export interface OnboardingStatus {
  has_profile_basics: boolean
  experience_count: number
  resume_count: number
  has_preferences: boolean
}
