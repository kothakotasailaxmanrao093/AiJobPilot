/**
 * One job in full. The description is plain text (the backend strips the
 * board's HTML), so it is rendered as text and never as markup.
 *
 * "Prepare application" creates a draft packet; the user applies on the
 * company's own site. A job the user added by link can also be removed here.
 */
import { ArrowLeft, Building2, ExternalLink, MapPin } from 'lucide-react'
import { useCallback, useState } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import { Button } from '../../../components/ui/Button'
import tableStyles from '../../../components/ui/DataTable.module.css'
import { Alert, Badge, Card } from '../../../components/ui/Feedback'
import { Dialog } from '../../../components/ui/Dialog'
import { Spinner } from '../../../components/ui/Spinner'
import { describeError } from '../../../lib/api/apiError'
import { formatDate } from '../../../lib/formatters'
import { useApiResource } from '../../../lib/hooks/useApiResource'
import { applicationsApi } from '../../applications/api/applicationsApi'
import { STATUS_LABELS } from '../../applications/statusPresentation'
import { matchesApi } from '../../matches/api/matchesApi'
import { MatchBreakdown } from '../../matches/components/MatchBreakdown'
import { MissingInputsAlert } from '../../matches/components/MissingInputsAlert'
import { ScoreBadge } from '../../matches/components/ScoreBadge'
import { jobsApi } from '../api/jobsApi'
import { EMPLOYMENT_LABELS, WORKPLACE_LABELS, formatSalary } from '../jobFormatting'
import { FEED_SOURCES, PROVIDER_LABELS, isFeedProvider } from '../types'
import styles from './JobDetailPage.module.css'

export function JobDetailPage() {
  const { jobId = '' } = useParams()
  const location = useLocation()
  // Lists pass where they were (path + filters) so Back returns there.
  const from = location.state as {
    returnTo?: string
    fromPath?: string
    fromLabel?: string
    justAdded?: boolean
  } | null
  const backPath = from?.fromPath ?? '/app/jobs'
  const backLink = from?.returnTo ? `${backPath}?${from.returnTo}` : backPath
  const backLabel = from?.fromLabel ?? 'Back to jobs'

  const loadJob = useCallback((signal: AbortSignal) => jobsApi.getJob(jobId, signal), [jobId])
  const job = useApiResource(loadJob)
  const loadMatch = useCallback((signal: AbortSignal) => matchesApi.getJobMatch(jobId, signal), [jobId])
  const match = useApiResource(loadMatch)
  const loadExisting = useCallback(
    (signal: AbortSignal) => applicationsApi.listApplications({ page: 1, pageSize: 1, jobId }, signal),
    [jobId],
  )
  const existing = useApiResource(loadExisting)
  const existingApplication = existing.data?.items[0]
  const navigate = useNavigate()
  const [isPreparing, setIsPreparing] = useState(false)
  const [prepareError, setPrepareError] = useState<string | null>(null)
  const [isRemoveOpen, setIsRemoveOpen] = useState(false)

  async function prepareApplication() {
    setIsPreparing(true)
    setPrepareError(null)
    try {
      const prepared = await applicationsApi.prepare(jobId)
      navigate(`/app/applications/${prepared.application.id}`, { state: { warnings: prepared.warnings } })
    } catch (error) {
      setPrepareError(describeError(error))
      setIsPreparing(false)
    }
  }
  const salary = job.data ? formatSalary(job.data.salary) : null

  return (
    <>
      <Link className={styles.backLink} to={backLink}>
        <ArrowLeft aria-hidden="true" />
        {backLabel}
      </Link>

      {job.errorMessage && (
        <Alert tone="danger" title="Could not load this job">
          {job.errorMessage}{' '}
          <Button variant="ghost" size="sm" onClick={job.reload}>
            Retry
          </Button>
        </Alert>
      )}

      {job.isLoading && !job.data ? (
        <div className={tableStyles.loadingRow}>
          <Spinner label="Loading job" />
        </div>
      ) : (
        job.data && (
          <article className={styles.layout}>
            <header className={styles.header}>
              <h1 className={styles.title}>{job.data.title}</h1>
              <p className={styles.meta}>
                <span>
                  <Building2 aria-hidden="true" />
                  {job.data.company_name}
                </span>
                {job.data.location && (
                  <span>
                    <MapPin aria-hidden="true" />
                    {job.data.location}
                  </span>
                )}
              </p>
              <div className={styles.tags}>
                {job.data.workplace !== 'UNKNOWN' && <Badge tone="info">{WORKPLACE_LABELS[job.data.workplace]}</Badge>}
                {job.data.employment_type && <Badge>{EMPLOYMENT_LABELS[job.data.employment_type]}</Badge>}
                {job.data.department && <Badge>{job.data.department}</Badge>}
                {salary && <Badge tone="success">{salary}</Badge>}
              </div>
            </header>

            {from?.justAdded && job.data.added_by_you && (
              <Alert tone="success" title="Job added">
                Only you can see it. Your fit is below; prepare your application when you are ready.
              </Alert>
            )}

            {!job.data.is_active && (
              <Alert tone="warning" title="This job is closed">
                It was removed from {job.data.company_name}'s job board on {formatDate(job.data.closed_at)}.
              </Alert>
            )}

            <div className={styles.columns}>
              <div className={styles.main}>
                <Card
                  title="How well this fits you"
                  description="Calculated from your profile and job preferences."
                  actions={match.data ? <ScoreBadge score={match.data.score} size="lg" /> : undefined}
                >
                  {match.errorMessage ? (
                    <Alert tone="warning">Could not calculate your fit: {match.errorMessage}</Alert>
                  ) : match.data ? (
                    <>
                      <MissingInputsAlert missing={match.data.missing_inputs} />
                      <MatchBreakdown match={match.data} />
                    </>
                  ) : (
                    <Spinner label="Calculating your fit" />
                  )}
                </Card>
                <Card
                  title="About the role"
                  description={
                    job.data.provider === 'ADZUNA'
                      ? 'Adzuna shares a short summary only: open the job for the full description.'
                      : undefined
                  }
                  className={styles.descriptionCard}
                >
                  <div className={styles.description}>
                    {job.data.description ||
                      (job.data.added_by_you
                        ? 'You did not add a description, so your fit is based on the title, location and job type only.'
                        : 'The job board gave no description.')}
                  </div>
                </Card>
              </div>

              <aside className={styles.sidebar}>
                <Card>
                  {prepareError && <Alert tone="danger">{prepareError}</Alert>}
                  {existingApplication ? (
                    <Link className={styles.applyLink} to={`/app/applications/${existingApplication.id}`}>
                      Your application: {STATUS_LABELS[existingApplication.status]}
                    </Link>
                  ) : (
                    job.data.is_active &&
                    existing.data && (
                      <Button className={styles.prepareButton} onClick={prepareApplication} isLoading={isPreparing}>
                        Prepare application
                      </Button>
                    )
                  )}
                  {job.data.is_active ? (
                    <a
                      className={styles.siteLink}
                      href={job.data.apply_url}
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      {job.data.added_by_you
                        ? 'Open the job link'
                        : isFeedProvider(job.data.provider)
                          ? `View on ${FEED_SOURCES[job.data.provider].name}`
                          : 'View on company site'}
                      <ExternalLink aria-hidden="true" />
                    </a>
                  ) : (
                    <p className={styles.closedNote}>Applications are closed.</p>
                  )}
                  {job.data.added_by_you || !job.data.provider ? (
                    <dl className={styles.facts}>
                      <div>
                        <dt>Source</dt>
                        <dd>Added by you, by link (only you can see it)</dd>
                      </div>
                      <div>
                        <dt>Added</dt>
                        <dd>{formatDate(job.data.first_seen_at)}</dd>
                      </div>
                    </dl>
                  ) : (
                    <dl className={styles.facts}>
                      <div>
                        <dt>Posted</dt>
                        <dd>{job.data.posted_at ? formatDate(job.data.posted_at) : 'Not given by the job board'}</dd>
                      </div>
                      <div>
                        <dt>First seen by JobPilot</dt>
                        <dd>{formatDate(job.data.first_seen_at)}</dd>
                      </div>
                      <div>
                        <dt>Source</dt>
                        <dd>
                          {isFeedProvider(job.data.provider) ? (
                            <a href={FEED_SOURCES[job.data.provider].url} target="_blank" rel="noopener noreferrer">
                              Jobs by {FEED_SOURCES[job.data.provider].name}
                            </a>
                          ) : (
                            `${PROVIDER_LABELS[job.data.provider]} job board`
                          )}
                        </dd>
                      </div>
                    </dl>
                  )}
                  {job.data.added_by_you && (
                    <Button variant="ghost" size="sm" onClick={() => setIsRemoveOpen(true)}>
                      Remove this job
                    </Button>
                  )}
                </Card>
              </aside>
            </div>
          </article>
        )
      )}
      {job.data?.added_by_you && (
        <RemoveManualJobDialog
          isOpen={isRemoveOpen}
          jobId={jobId}
          title={job.data.title}
          onClose={() => setIsRemoveOpen(false)}
          onRemoved={() => navigate('/app/jobs?mine=1', { replace: true })}
        />
      )}
    </>
  )
}

interface RemoveManualJobDialogProps {
  isOpen: boolean
  jobId: string
  title: string
  onClose: () => void
  onRemoved: () => void
}

function RemoveManualJobDialog({ isOpen, jobId, title, onClose, onRemoved }: RemoveManualJobDialogProps) {
  const [isRemoving, setIsRemoving] = useState(false)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)

  async function confirmRemove() {
    setIsRemoving(true)
    setErrorMessage(null)
    try {
      await jobsApi.deleteManualJob(jobId)
      onRemoved()
    } catch (error) {
      setErrorMessage(describeError(error))
      setIsRemoving(false)
    }
  }

  return (
    <Dialog
      isOpen={isOpen}
      onClose={onClose}
      title="Remove this job?"
      description={`"${title}" will be removed from your jobs and matches.`}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="danger" isLoading={isRemoving} onClick={confirmRemove}>
            Remove job
          </Button>
        </>
      }
    >
      {errorMessage ? (
        <Alert tone="danger">{errorMessage}</Alert>
      ) : (
        <p>An application you already prepared for it is kept, with the job's title, company and link.</p>
      )}
    </Dialog>
  )
}
