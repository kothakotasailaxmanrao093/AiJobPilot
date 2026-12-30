/**
 * Apply queue: every prepared application, ready to send, on one page.
 *
 * "Prepare all" drafts applications for all of the user's strong matches at
 * once. Then, for each: open the company's application form, copy the ready
 * answers and cover letter, submit there, and tick it off here. JobPilot never
 * submits anything itself: employers only accept applications through their
 * own forms, and the user stays in control of what is sent in their name.
 */
import { CheckCircle2, ExternalLink, ListChecks } from 'lucide-react'
import { useCallback, useState } from 'react'
import { Link } from 'react-router-dom'
import { Button } from '../../../components/ui/Button'
import tableStyles from '../../../components/ui/DataTable.module.css'
import { Alert, Badge, Card, EmptyState, PageHeader } from '../../../components/ui/Feedback'
import { SelectField } from '../../../components/ui/FormField'
import { Spinner } from '../../../components/ui/Spinner'
import { describeError } from '../../../lib/api/apiError'
import { useApiResource } from '../../../lib/hooks/useApiResource'
import { ScoreBadge } from '../../matches/components/ScoreBadge'
import { resumesApi } from '../../resumes/api/resumesApi'
import { applicationsApi } from '../api/applicationsApi'
import { CopyButton } from '../components/CopyButton'
import type { Application, ApplicationSummary } from '../types'
import styles from './ApplyQueue.module.css'

const QUEUE_SIZE = 50
const BATCH_LIMIT = 50
const SCORE_OPTIONS = [
  { value: '90', label: '90 or more (excellent fits)' },
  { value: '80', label: '80 or more' },
  { value: '75', label: '75 or more (strong fits)' },
  { value: '65', label: '65 or more' },
  { value: '50', label: '50 or more (everything eligible)' },
]

type Message = { tone: 'success' | 'info' | 'danger'; text: string }

export function ApplyQueuePage() {
  const [minScore, setMinScore] = useState('75')
  const [isPreparing, setIsPreparing] = useState(false)
  const [message, setMessage] = useState<Message | null>(null)

  const loadQueue = useCallback(
    (signal: AbortSignal) =>
      applicationsApi.listApplications({ page: 1, pageSize: QUEUE_SIZE, statuses: ['PREPARED', 'APPROVED'] }, signal),
    [],
  )
  const queue = useApiResource(loadQueue)

  async function prepareAll() {
    setIsPreparing(true)
    setMessage(null)
    try {
      const result = await applicationsApi.prepareForMatches(Number(minScore), BATCH_LIMIT)
      const count = result.prepared.length
      const parts = [
        count === 0
          ? 'No new applications to prepare at this score.'
          : `Prepared ${count} ${count === 1 ? 'application' : 'applications'}.`,
      ]
      if (result.already_prepared) parts.push(`${result.already_prepared} of your matches already had one.`)
      if (count === BATCH_LIMIT) parts.push('Click again for the next batch.')
      setMessage({ tone: count ? 'success' : 'info', text: parts.join(' ') })
      queue.reload()
    } catch (error) {
      setMessage({ tone: 'danger', text: describeError(error) })
    } finally {
      setIsPreparing(false)
    }
  }

  function markedApplied(item: ApplicationSummary) {
    setMessage({ tone: 'success', text: `Marked as applied: ${item.job.title} at ${item.job.company_name}.` })
    queue.reload()
  }

  const items = queue.data?.items ?? []

  return (
    <>
      <PageHeader
        title="Apply queue"
        description="Every application JobPilot prepared for you, ready to send. Open each form, paste the ready answers, submit on the company's site, then tick it off here."
      />
      <Card title="Prepare applications for all your matches">
        <div className={styles.prepareRow}>
          <SelectField
            label="Match score"
            value={minScore}
            onChange={(event) => setMinScore(event.target.value)}
            options={SCORE_OPTIONS}
          />
          <Button onClick={prepareAll} isLoading={isPreparing}>
            Prepare all
          </Button>
        </div>
        <p className={tableStyles.secondaryText}>
          Drafts a cover letter and form answers from your profile for each matching job (up to {BATCH_LIMIT} at a
          time). Nothing is sent to any employer.
        </p>
        {message && <Alert tone={message.tone}>{message.text}</Alert>}
      </Card>

      <section className={styles.queue} aria-labelledby="queue-title">
        <h2 id="queue-title" className={styles.queueTitle}>
          Ready to apply {queue.data ? `(${queue.data.total})` : ''}
        </h2>
        {queue.errorMessage && (
          <Alert tone="danger" title="Could not load your queue">
            {queue.errorMessage}{' '}
            <Button variant="ghost" size="sm" onClick={queue.reload}>
              Retry
            </Button>
          </Alert>
        )}
        {queue.isLoading && !queue.data ? (
          <Spinner label="Loading your queue" />
        ) : items.length === 0 ? (
          <Card>
            <EmptyState
              icon={<ListChecks />}
              title="Nothing waiting"
              description="Use Prepare all above, or prepare a single job from its page."
              action={<Link to="/app/matches">See your matches</Link>}
            />
          </Card>
        ) : (
          <ol className={styles.items}>
            {items.map((item, index) => (
              <QueueItem key={item.id} item={item} position={index + 1} onApplied={markedApplied} />
            ))}
          </ol>
        )}
        {queue.data && queue.data.total > items.length && (
          <p className={tableStyles.secondaryText}>
            Showing the {items.length} most recent. Apply to these and the rest appear here.
          </p>
        )}
      </section>
    </>
  )
}

interface QueueItemProps {
  item: ApplicationSummary
  position: number
  onApplied: (item: ApplicationSummary) => void
}

function QueueItem({ item, position, onApplied }: QueueItemProps) {
  const [details, setDetails] = useState<Application | null>(null)
  const [isOpen, setIsOpen] = useState(false)
  const [isLoading, setIsLoading] = useState(false)
  const [isMarking, setIsMarking] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const panelId = `queue-item-${item.id}`

  async function toggle() {
    const next = !isOpen
    setIsOpen(next)
    if (next && !details) {
      setIsLoading(true)
      setError(null)
      try {
        setDetails(await applicationsApi.getApplication(item.id))
      } catch (loadError) {
        setError(describeError(loadError))
      } finally {
        setIsLoading(false)
      }
    }
  }

  async function markApplied() {
    setIsMarking(true)
    setError(null)
    try {
      // Saying "I submitted it" is the approval: approve first if needed, then record it.
      if (item.status === 'PREPARED') await applicationsApi.approve(item.id)
      await applicationsApi.confirmSubmitted(item.id, 'Applied from the apply queue.')
      onApplied(item)
    } catch (markError) {
      setError(describeError(markError))
      setIsMarking(false)
    }
  }

  return (
    <li className={styles.item}>
      <div className={styles.itemHeader}>
        <span className={styles.position} aria-hidden="true">
          {position}
        </span>
        <div className={styles.itemTitle}>
          <Link to={`/app/applications/${item.id}`} className={styles.titleLink}>
            {item.job.title}
          </Link>
          <div className={tableStyles.secondaryText}>
            {item.job.company_name}
            {item.job.location ? ` · ${item.job.location}` : ''}
            {item.origin === 'AUTOMATION' ? ' · prepared automatically' : ''}
          </div>
        </div>
        {item.match_score !== null && <ScoreBadge score={item.match_score} />}
      </div>
      <div className={styles.actions}>
        <a className={styles.openForm} href={item.job.apply_url} target="_blank" rel="noopener noreferrer">
          Open application form
          <ExternalLink aria-hidden="true" />
        </a>
        <Button variant="secondary" size="sm" aria-expanded={isOpen} aria-controls={panelId} onClick={toggle}>
          {isOpen ? 'Hide answers' : 'Show answers to paste'}
        </Button>
        <Button size="sm" leadingIcon={<CheckCircle2 />} isLoading={isMarking} onClick={markApplied}>
          I've applied
        </Button>
      </div>
      {error && <Alert tone="danger">{error}</Alert>}
      {isOpen && (
        <div id={panelId} className={styles.panel}>
          {isLoading ? (
            <Spinner label="Loading answers" />
          ) : (
            details && <Answers application={details} />
          )}
        </div>
      )}
    </li>
  )
}

function Answers({ application }: { application: Application }) {
  const [downloadError, setDownloadError] = useState<string | null>(null)
  const filled = application.answers.filter((answer) => answer.value)
  const missing = application.answers.filter((answer) => !answer.value)

  async function downloadResume() {
    if (!application.resume_id) return
    setDownloadError(null)
    try {
      const blob = await resumesApi.downloadResume(application.resume_id)
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = application.resume_filename ?? 'resume'
      link.click()
      URL.revokeObjectURL(url)
    } catch (error) {
      setDownloadError(describeError(error))
    }
  }

  return (
    <>
      <div className={styles.resumeRow}>
        <span>
          Resume: <strong>{application.resume_filename ?? 'none chosen'}</strong>
        </span>
        {application.resume_id ? (
          <Button variant="ghost" size="sm" onClick={downloadResume}>
            Download to upload
          </Button>
        ) : (
          <Link to="/app/resumes">Upload a resume</Link>
        )}
      </div>
      {downloadError && <Alert tone="danger">{downloadError}</Alert>}
      <dl className={styles.answers}>
        {filled.map((answer) => (
          <div key={answer.key} className={styles.answer}>
            <dt>{answer.label}</dt>
            <dd>
              <span>{answer.value}</span>
              <CopyButton text={answer.value ?? ''} label={`Copy ${answer.label.toLowerCase()}`} iconOnly />
            </dd>
          </div>
        ))}
      </dl>
      {missing.length > 0 && (
        <p className={tableStyles.secondaryText}>
          Not in your profile, so type these on the form: {missing.map((answer) => answer.label).join(', ')}.
        </p>
      )}
      <div className={styles.coverLetter}>
        <div className={styles.coverLetterHeader}>
          <strong>Cover letter</strong>
          <Badge>{application.cover_letter.length} characters</Badge>
          <CopyButton text={application.cover_letter} label="Copy cover letter" />
        </div>
        {/* The letter scrolls, so it takes keyboard focus to let keyboard users scroll it too. */}
        <p className={styles.coverLetterText} tabIndex={0} aria-label="Cover letter text">
          {application.cover_letter}
        </p>
      </div>
    </>
  )
}
