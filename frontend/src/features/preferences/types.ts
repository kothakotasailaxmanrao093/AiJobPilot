/** Mirrors backend `WorkplacePreference`. */
export type WorkplacePreference = 'REMOTE_ONLY' | 'HYBRID_OR_REMOTE' | 'ANY'

/** Mirrors backend `EmploymentType`. */
export type EmploymentType = 'FULL_TIME' | 'PART_TIME' | 'CONTRACT' | 'INTERNSHIP'

/** Mirrors backend `UpdatePreferencesRequest`. */
export interface PreferencesInput {
  desired_titles: string[]
  locations: string[]
  workplace: WorkplacePreference
  employment_types: EmploymentType[]
  minimum_salary: number | null
  salary_currency: string | null
  excluded_companies: string[]
}

/** Mirrors backend `PreferencesResponse`. `updated_at` is null until first saved. */
export interface Preferences extends PreferencesInput {
  updated_at: string | null
}
