/**
 * Browse jobs gathered from the company job boards an admin has added, plus
 * any jobs the user added by link themselves (visible only to them).
 *
 * Filters live in the URL (?q=&location=&…) so a search can be bookmarked,
 * shared, and restored with the back button after opening a job.
 */
import { Briefcase, Building2, Link2, MapPin } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { Button } from '../../../components/ui/Button'
import tableStyles from '../../../components/ui/DataTable.module.css'
import { Alert, Badge, Card, EmptyState, PageHeader } from '../../../components/ui/Feedback'
import { CheckboxField, SelectField, TextField } from '../../../components/ui/FormField'
import { Pagination } from '../../../components/ui/Pagination'
import { Spinner } from '../../../components/ui/Spinner'
import { useApiResource } from '../../../lib/hooks/useApiResource'
import { useAuth } from '../../auth/context/authContext'
import { jobsApi } from '../api/jobsApi'
import { AddManualJobDialog } from '../components/AddManualJobDialog'
import { EMPLOYMENT_LABELS, WORKPLACE_LABELS, formatPostedAgo, formatSalary } from '../jobFormatting'
import { FEED_SOURCES, type JobEmploymentType, type JobSummary, type Workplace, isFeedProvider } from '../types'
import styles from './JobsPage.module.css'

const PAGE_SIZE = 20
const SEARCH_DEBOUNCE_MS = 350

export function JobsPage() {
  const { user } = useAuth()
  const [searchParams, setSearchParams] = useSearchParams()
  const q = searchParams.get('q') ?? ''
  const location = searchParams.get('location') ?? ''
  const workplace = (searchParams.get('workplace') ?? '') as Workplace | ''
  const employmentType = (searchParams.get('type') ?? '') as JobEmploymentType | ''
  const postedWithinDays = Number(searchParams.get('days')) || ''
  const hideExcludedCompanies = searchParams.get('excluded') !== 'show'
  const addedByMe = searchParams.get('mine') === '1'
  const navigate = useNavigate()
  const [isAddOpen, setIsAddOpen] = useState(false)
  const [addDialogKey, setAddDialogKey] = useState(0)

  function openAddDialog() {
    setAddDialogKey((key) => key + 1)
    setIsAddOpen(true)
  }
  const page = Math.max(1, Number(searchParams.get('page')) || 1)

  // Text boxes update the URL after the user pauses typing.
  const [qInput, setQInput] = useState(q)
  const [locationInput, setLocationInput] = useState(location)

  /** Sets (or clears) URL filters; any filter change returns to page 1. */
  const updateFilters = useCallback(
    (changes: Record<string, string>) => {
      setSearchParams(
        (current) => {
          const next = new URLSearchParams(current)
          for (const [key, value] of Object.entries(changes)) {
            if (value) next.set(key, value)
            else next.delete(key)
          }
          if (!('page' in changes)) next.delete('page')
          return next
        },
        { replace: true },
      )
    },
    [setSearchParams],
  )

  useEffect(() => {
    const timer = setTimeout(() => {
      if (qInput.trim() !== q || locationInput.trim() !== location) {
        updateFilters({ q: qInput.trim(), location: locationInput.trim() })
      }
    }, SEARCH_DEBOUNCE_MS)
    return () => clearTimeout(timer)
  }, [qInput, locationInput, q, location, updateFilters])

  const loadJobs = useCallback(
    (signal: AbortSignal) =>
      jobsApi.searchJobs(
        {
          page,
          pageSize: PAGE_SIZE,
          q,
          location,
          workplace,
          employmentType,
          postedWithinDays,
          hideExcludedCompanies,
          addedByMe,
        },
        signal,
      ),
    [page, q, location, workplace, employmentType, postedWithinDays, hideExcludedCompanies, addedByMe],
  )
  const jobs = useApiResource(loadJobs)
  const hasFilters = Boolean(q || location || workplace || employmentType || postedWithinDays || addedByMe)

  function clearFilters() {
    setQInput('')
    setLocationInput('')
    setSearchParams({}, { replace: true })
  }

  return (
    <>
      <PageHeader
        title="Jobs"
        description="Open roles from the company job boards added to JobPilot, and jobs you added by link, newest first."
        actions={
          <Button leadingIcon={<Link2 />} onClick={openAddDialog}>
            Add a job by link
          </Button>
        }
      />
      <Card>
        <div className={styles.filters}>
          <TextField
            label="Search"
            type="search"
            placeholder="Title, company or team"
            value={qInput}
            onChange={(event) => setQInput(event.target.value)}
          />
          <TextField
            label="Location"
            type="search"
            placeholder="City or country"
            value={locationInput}
            onChange={(event) => setLocationInput(event.target.value)}
          />
          <SelectField
            label="Workplace"
            value={workplace}
            onChange={(event) => updateFilters({ workplace: event.target.value })}
            options={[
              { value: '', label: 'Any workplace' },
              { value: 'REMOTE', label: 'Remote' },
              { value: 'HYBRID', label: 'Hybrid' },
              { value: 'ONSITE', label: 'On-site' },
            ]}
          />
          <SelectField
            label="Job type"
            value={employmentType}
            onChange={(event) => updateFilters({ type: event.target.value })}
            options={[
              { value: '', label: 'Any type' },
              ...Object.entries(EMPLOYMENT_LABELS).map(([value, label]) => ({ value, label })),
            ]}
          />
          <SelectField
            label="Posted"
            value={String(postedWithinDays)}
            onChange={(event) => updateFilters({ days: event.target.value })}
            options={[
              { value: '', label: 'Any time' },
              { value: '1', label: 'Last 24 hours' },
              { value: '7', label: 'Last 7 days' },
              { value: '30', label: 'Last 30 days' },
            ]}
          />
        </div>
        <div className={styles.filterFooter}>
          <div className={styles.toggles}>
            <CheckboxField
              label="Hide companies I excluded"
              description="From your job preferences."
              checked={hideExcludedCompanies}
              onChange={(event) => updateFilters({ excluded: event.target.checked ? '' : 'show' })}
            />
            <CheckboxField
              label="Only jobs I added"
              description="Jobs you added by link."
              checked={addedByMe}
              onChange={(event) => updateFilters({ mine: event.target.checked ? '1' : '' })}
            />
          </div>
          {hasFilters && (
            <Button variant="ghost" size="sm" onClick={clearFilters}>
              Clear filters
            </Button>
          )}
        </div>
        {(workplace || employmentType) && (
          <p className={styles.filterNote}>
            Jobs whose board does not state {workplace && !employmentType ? 'a workplace' : workplace ? 'these details' : 'a job type'} are
            hidden by this filter.
          </p>
        )}

        {jobs.errorMessage && (
          <Alert tone="danger" title="Could not load jobs">
            {jobs.errorMessage}{' '}
            <Button variant="ghost" size="sm" onClick={jobs.reload}>
              Retry
            </Button>
          </Alert>
        )}

        {jobs.isLoading && !jobs.data ? (
          <div className={tableStyles.loadingRow}>
            <Spinner label="Loading jobs" />
          </div>
        ) : jobs.data && jobs.data.items.length === 0 ? (
          hasFilters ? (
            <EmptyState
              icon={<Briefcase />}
              title="No jobs match these filters"
              description="Try a broader search or clear the filters."
              action={
                <Button variant="secondary" onClick={clearFilters}>
                  Clear filters
                </Button>
              }
            />
          ) : (
            <EmptyState
              icon={<Briefcase />}
              title="No jobs yet"
              description={
                user?.role === 'SUPER_ADMIN'
                  ? 'Add a company job board and JobPilot will gather its open roles. You can also add a job you found elsewhere by its link.'
                  : 'Jobs appear here once an admin adds company job boards to JobPilot. Meanwhile, add a job you found elsewhere by its link.'
              }
              action={
                user?.role === 'SUPER_ADMIN' ? (
                  <Link className={styles.emptyLink} to="/app/admin/job-sources">
                    Add a job board
                  </Link>
                ) : undefined
              }
            />
          )
        ) : (
          jobs.data && (
            <>
              <ul className={styles.jobList} aria-busy={jobs.isLoading}>
                {jobs.data.items.map((job) => (
                  <JobCard key={job.id} job={job} returnTo={searchParams.toString()} />
                ))}
              </ul>
              <Pagination
                page={page}
                pageSize={PAGE_SIZE}
                total={jobs.data.total}
                onPageChange={(nextPage) => updateFilters({ page: nextPage > 1 ? String(nextPage) : '' })}
              />
            </>
          )
        )}
      </Card>
      <AddManualJobDialog
        key={addDialogKey}
        isOpen={isAddOpen}
        onClose={() => setIsAddOpen(false)}
        onAdded={(job) => {
          setIsAddOpen(false)
          navigate(`/app/jobs/${job.id}`, { state: { justAdded: true } })
        }}
      />
    </>
  )
}

function JobCard({ job, returnTo }: { job: JobSummary; returnTo: string }) {
  const salary = formatSalary(job.salary)
  return (
    <li className={styles.jobCard}>
      <h2 className={styles.jobTitle}>
        <Link to={`/app/jobs/${job.id}`} state={{ returnTo }}>
          {job.title}
        </Link>
      </h2>
      <p className={styles.jobMeta}>
        <span>
          <Building2 aria-hidden="true" />
          {job.company_name}
        </span>
        {job.location && (
          <span>
            <MapPin aria-hidden="true" />
            {job.location}
          </span>
        )}
      </p>
      <div className={styles.jobTags}>
        {job.added_by_you && <Badge tone="warning">Added by you</Badge>}
        {/* Feeds' terms ask that their jobs are credited wherever they are listed. */}
        {isFeedProvider(job.provider) && <Badge>Via {FEED_SOURCES[job.provider].name}</Badge>}
        {job.workplace !== 'UNKNOWN' && <Badge tone="info">{WORKPLACE_LABELS[job.workplace]}</Badge>}
        {job.employment_type && <Badge>{EMPLOYMENT_LABELS[job.employment_type]}</Badge>}
        {job.department && <Badge>{job.department}</Badge>}
        {salary && <Badge tone="success">{salary}</Badge>}
      </div>
      <p className={styles.jobPosted}>{formatPostedAgo(job.posted_at)}</p>
    </li>
  )
}
