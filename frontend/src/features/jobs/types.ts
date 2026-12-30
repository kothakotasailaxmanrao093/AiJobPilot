/** Mirrors backend `JobProvider`: the job board a job was read from. */
export type JobProvider =
  | 'GREENHOUSE'
  | 'LEVER'
  | 'ASHBY'
  | 'WORKABLE'
  | 'SMARTRECRUITERS'
  | 'RECRUITEE'
  /** Job feeds: jobs from many companies (Adzuna needs a key; the remote feeds do not). */
  | 'ADZUNA'
  | 'HIMALAYAS'
  | 'JOBICY'

export type FeedProvider = 'ADZUNA' | 'HIMALAYAS' | 'JOBICY'

/** Providers that are one company's job board (added by board name). */
export type BoardProvider = Exclude<JobProvider, FeedProvider>

/** Where a feed's jobs come from. Their terms ask for a visible credit with a link. */
export const FEED_SOURCES: Record<FeedProvider, { name: string; url: string }> = {
  ADZUNA: { name: 'Adzuna', url: 'https://www.adzuna.in' },
  HIMALAYAS: { name: 'Himalayas', url: 'https://himalayas.app' },
  JOBICY: { name: 'Jobicy', url: 'https://jobicy.com' },
}

export function isFeedProvider(provider: JobProvider | null | undefined): provider is FeedProvider {
  return provider === 'ADZUNA' || provider === 'HIMALAYAS' || provider === 'JOBICY'
}

export const PROVIDER_LABELS: Record<JobProvider, string> = {
  GREENHOUSE: 'Greenhouse',
  LEVER: 'Lever',
  ASHBY: 'Ashby',
  WORKABLE: 'Workable',
  SMARTRECRUITERS: 'SmartRecruiters',
  RECRUITEE: 'Recruitee',
  ADZUNA: 'Adzuna',
  HIMALAYAS: 'Himalayas',
  JOBICY: 'Jobicy',
}

/** Mirrors backend `Workplace`. UNKNOWN means the job board did not say. */
export type Workplace = 'REMOTE' | 'HYBRID' | 'ONSITE' | 'UNKNOWN'

/** Mirrors backend `EmploymentType`. */
export type JobEmploymentType = 'FULL_TIME' | 'PART_TIME' | 'CONTRACT' | 'INTERNSHIP'

export interface Salary {
  minimum: number | null
  maximum: number | null
  currency: string | null
  interval: string | null
}

/** Mirrors backend `JobSummaryResponse`. */
export interface JobSummary {
  id: string
  title: string
  company_name: string
  location: string | null
  workplace: Workplace
  employment_type: JobEmploymentType | null
  department: string | null
  salary: Salary | null
  posted_at: string | null
  /** null for a job the user added by link. */
  provider: JobProvider | null
  /** True for a job the user added by link; only they can see it. */
  added_by_you: boolean
}

/** Mirrors backend `JobDetailResponse`. `description` is plain text. */
export interface JobDetail extends JobSummary {
  description: string
  apply_url: string
  is_active: boolean
  first_seen_at: string
  last_seen_at: string
  closed_at: string | null
}

export interface JobSearchQuery {
  page: number
  pageSize: number
  q?: string
  location?: string
  workplace?: Workplace | ''
  employmentType?: JobEmploymentType | ''
  postedWithinDays?: number | ''
  hideExcludedCompanies?: boolean
  addedByMe?: boolean
}

/** Mirrors backend `AddManualJobRequest`: a job the user found elsewhere. */
export interface ManualJobInput {
  url: string
  title: string
  company_name: string
  location: string | null
  workplace: Workplace
  employment_type: JobEmploymentType | null
  description: string
}
