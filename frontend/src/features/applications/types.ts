import type { EligibilityCheck } from '../matches/types'

/** Mirrors backend `ApplicationStatus`. */
export type ApplicationStatus =
  | 'PREPARED'
  | 'APPROVED'
  | 'SUBMITTED'
  | 'INTERVIEWING'
  | 'OFFER'
  | 'REJECTED'
  | 'WITHDRAWN'

export interface JobSnapshot {
  title: string
  company_name: string
  location: string | null
  apply_url: string
}

export interface ApplicationSummary {
  id: string
  job_id: string
  status: ApplicationStatus
  origin: 'USER' | 'AUTOMATION'
  job: JobSnapshot
  match_score: number | null
  created_at: string
  updated_at: string
  submitted_at: string | null
}

export interface ApplicationAnswer {
  key: string
  label: string
  /** null: not in the profile; the employer's form will ask for it. */
  value: string | null
}

export interface Application extends ApplicationSummary {
  resume_id: string | null
  resume_filename: string | null
  cover_letter: string
  answers: ApplicationAnswer[]
  notes: string
  approved_at: string | null
  closed_at: string | null
  allowed_next: ApplicationStatus[]
}

export interface PreparedApplication {
  application: Application
  warnings: EligibilityCheck[]
}

/** Mirrors backend `BatchPrepareResponse`. */
export interface BatchPrepareResult {
  prepared: ApplicationSummary[]
  already_prepared: number
  failed: number
}

export interface ApplicationEvent {
  from_status: ApplicationStatus | null
  to_status: ApplicationStatus
  note: string | null
  created_at: string
}
