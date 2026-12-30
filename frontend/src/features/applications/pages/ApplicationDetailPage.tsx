/**
 * One application: review and edit the packet, approve it, open the
 * company's apply page, confirm once applied, then record what happens.
 *
 * JobPilot never submits for the user. "Applied" is recorded only when the
 * user confirms they applied on the company's site.
 */
import { ArrowLeft, ExternalLink } from 'lucide-react'
import { useCallback, useState } from 'react'
import { Link, useLocation, useParams } from 'react-router-dom'
import { Button } from '../../../components/ui/Button'
import tableStyles from '../../../components/ui/DataTable.module.css'
import { Dialog } from '../../../components/ui/Dialog'
import { Alert, Badge, Card } from '../../../components/ui/Feedback'
import { SelectField, TextAreaField, TextField } from '../../../components/ui/FormField'
import { Spinner } from '../../../components/ui/Spinner'
import { describeError } from '../../../lib/api/apiError'
import { formatDateTime } from '../../../lib/formatters'
import { useApiResource } from '../../../lib/hooks/useApiResource'
import { resumesApi } from '../../resumes/api/resumesApi'
import { applicationsApi } from '../api/applicationsApi'
import { CopyButton } from '../components/CopyButton'
import { STATUS_LABELS, STATUS_TONES } from '../statusPresentation'
import type { EligibilityCheck } from '../../matches/types'
import type { Application, ApplicationStatus } from '../types'
import styles from './Applications.module.css'

type Message = { tone: 'success' | 'danger'; text: string }
type PendingAction = 'submitted' | 'withdraw' | null

const OUTCOMES: Array<{ status: 'INTERVIEWING' | 'OFFER' | 'REJECTED'; label: string }> = [
  { status: 'INTERVIEWING', label: 'Interviewing' },
  { status: 'OFFER', label: 'Got an offer' },
  { status: 'REJECTED', label: 'Rejected' },
]

export function ApplicationDetailPage() {
  const { applicationId = '' } = useParams()
  const loadApplication = useCallback(
    (signal: AbortSignal) => applicationsApi.getApplication(applicationId, signal),
    [applicationId],
  )
  const application = useApiResource(loadApplication)
  const loadTimeline = useCallback(
    (signal: AbortSignal) => applicationsApi.timeline(applicationId, signal),
    [applicationId],
  )
  const timeline = useApiResource(loadTimeline)
  const [message, setMessage] = useState<Message | null>(null)
  const [busy, setBusy] = useState(false)
  const [pending, setPending] = useState<PendingAction>(null)
  // Preference checks the job failed, passed on right after preparing.
  const warnings = (useLocation().state as { warnings?: EligibilityCheck[] } | null)?.warnings ?? []

  async function run(action: () => Promise<Application>, successText: string) {
    setBusy(true)
    setMessage(null)
    try {
      await action()
      setMessage({ tone: 'success', text: successText })
      setPending(null)
    } catch (error) {
      setMessage({ tone: 'danger', text: describeError(error) })
    } finally {
      setBusy(false)
      application.reload()
      timeline.reload()
    }
  }

  const data = application.data
  return (
    <>
      <Link className={styles.backLink} to="/app/applications">
        <ArrowLeft aria-hidden="true" />
        Back to applications
      </Link>
      {application.errorMessage && (
        <Alert tone="danger" title="Could not load this application">
          {application.errorMessage}
        </Alert>
      )}
      {!data && application.isLoading && (
        <div className={tableStyles.loadingRow}>
          <Spinner label="Loading application" />
        </div>
      )}
      {data && (
        <>
          <header className={styles.header}>
            <h1 className={styles.title}>{data.job.title}</h1>
            <p className={styles.subtitle}>
              {data.job.company_name}
              {data.job.location && ` · ${data.job.location}`}
            </p>
            <div className={styles.actions}>
              <Badge tone={STATUS_TONES[data.status]}>{STATUS_LABELS[data.status]}</Badge>
              {data.match_score !== null && <Badge>Match {data.match_score}</Badge>}
              <Link to={`/app/jobs/${data.job_id}`}>View job</Link>
            </div>
          </header>
          {message && <Alert tone={message.tone}>{message.text}</Alert>}
          {warnings.length > 0 && data.status === 'PREPARED' && (
            <Alert tone="warning" title="This job does not fit your preferences">
              {warnings.map((check) => check.reason).join(' ')}
            </Alert>
          )}

          <div className={styles.layout}>
            <div className={styles.main}>
              <PacketEditor key={data.updated_at} application={data} onSaved={(text) => {
                setMessage({ tone: 'success', text })
                application.reload()
                timeline.reload()
              }} />
              <AnswersCard application={data} />
              <NotesCard key={`notes-${data.updated_at}`} application={data} onSaved={application.reload} />
            </div>

            <aside className={styles.side}>
              <Card title="Next step">
                <NextStep
                  application={data}
                  busy={busy}
                  onApprove={() => run(() => applicationsApi.approve(data.id), 'Approved. Apply on the company site, then confirm here.')}
                  onConfirmSubmitted={() => setPending('submitted')}
                  onOutcome={(status, label) =>
                    run(() => applicationsApi.recordOutcome(data.id, status), `Marked as ${label.toLowerCase()}.`)
                  }
                />
                {data.allowed_next.includes('WITHDRAWN') && (
                  <Button variant="ghost" size="sm" onClick={() => setPending('withdraw')}>
                    Withdraw application
                  </Button>
                )}
              </Card>
              <Card title="Timeline">
                {timeline.data ? (
                  <ol className={styles.timeline}>
                    {timeline.data.map((event, index) => (
                      <li key={`${event.created_at}-${index}`}>
                        <time dateTime={event.created_at}>{formatDateTime(event.created_at)}</time>
                        <p>
                          <strong>{STATUS_LABELS[event.to_status]}</strong>
                          {event.note && ` — ${event.note}`}
                        </p>
                      </li>
                    ))}
                  </ol>
                ) : (
                  <Spinner label="Loading timeline" />
                )}
              </Card>
            </aside>
          </div>

          <NoteDialog
            key={pending ?? 'closed'}
            isOpen={pending !== null}
            title={pending === 'withdraw' ? 'Withdraw application' : 'Confirm you applied'}
            description={
              pending === 'withdraw'
                ? 'This closes the application. It stays in your history.'
                : `Only confirm once you have submitted the application on ${data.job.company_name}'s site. JobPilot does not submit for you.`
            }
            confirmLabel={pending === 'withdraw' ? 'Withdraw' : 'Yes, I applied'}
            danger={pending === 'withdraw'}
            busy={busy}
            onClose={() => setPending(null)}
            onConfirm={(note) =>
              pending === 'withdraw'
                ? run(() => applicationsApi.withdraw(data.id, note), 'Application withdrawn.')
                : run(() => applicationsApi.confirmSubmitted(data.id, note), 'Recorded as applied. Good luck!')
            }
          />
        </>
      )}
    </>
  )
}

interface NextStepProps {
  application: Application
  busy: boolean
  onApprove: () => void
  onConfirmSubmitted: () => void
  onOutcome: (status: 'INTERVIEWING' | 'OFFER' | 'REJECTED', label: string) => void
}

function NextStep({ application, busy, onApprove, onConfirmSubmitted, onOutcome }: NextStepProps) {
  const next = new Set<ApplicationStatus>(application.allowed_next)
  if (application.status === 'PREPARED') {
    return (
      <div className={styles.stack}>
        <p className={styles.stepText}>Check the cover letter, resume and answers. Approve when you are happy with them.</p>
        <Button onClick={onApprove} isLoading={busy}>
          Approve application
        </Button>
      </div>
    )
  }
  if (application.status === 'APPROVED') {
    return (
      <div className={styles.stack}>
        <p className={styles.stepText}>
          Open the company&apos;s application page, use your packet to fill it in, and submit it there.
        </p>
        <a className={styles.primaryLink} href={application.job.apply_url} target="_blank" rel="noopener noreferrer">
          Open company application page
          <ExternalLink aria-hidden="true" />
        </a>
        <Button variant="secondary" onClick={onConfirmSubmitted}>
          I have applied
        </Button>
      </div>
    )
  }
  const outcomes = OUTCOMES.filter((outcome) => next.has(outcome.status))
  if (outcomes.length > 0) {
    return (
      <div className={styles.stack}>
        <p className={styles.stepText}>Heard back? Record what happened.</p>
        <div className={styles.actions}>
          {outcomes.map((outcome) => (
            <Button key={outcome.status} variant="secondary" size="sm" disabled={busy} onClick={() => onOutcome(outcome.status, outcome.label)}>
              {outcome.label}
            </Button>
          ))}
        </div>
      </div>
    )
  }
  return <p className={styles.stepText}>This application is {STATUS_LABELS[application.status].toLowerCase()}. Nothing more to do.</p>
}

function PacketEditor({ application, onSaved }: { application: Application; onSaved: (text: string) => void }) {
  const editable = application.status === 'PREPARED' || application.status === 'APPROVED'
  const [coverLetter, setCoverLetter] = useState(application.cover_letter)
  const [resumeId, setResumeId] = useState(application.resume_id ?? '')
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const loadResumes = useCallback((signal: AbortSignal) => resumesApi.listResumes(signal), [])
  const resumes = useApiResource(loadResumes)
  const changed = coverLetter !== application.cover_letter || resumeId !== (application.resume_id ?? '')

  async function save() {
    setSaving(true)
    setError(null)
    try {
      const updated = await applicationsApi.update(application.id, {
        cover_letter: coverLetter,
        ...(resumeId ? { resume_id: resumeId } : { clear_resume: true }),
      })
      onSaved(
        application.status === 'APPROVED' && updated.status === 'PREPARED'
          ? 'Saved. You changed an approved application, so approve it again.'
          : 'Saved.',
      )
    } catch (caught) {
      setError(describeError(caught))
    } finally {
      setSaving(false)
    }
  }

  return (
    <Card
      title="Your application"
      description={editable ? 'A draft built only from your profile. Edit it in your own words.' : undefined}
    >
      <div className={styles.stack}>
        {error && <Alert tone="danger">{error}</Alert>}
        <SelectField
          label="Resume"
          value={resumeId}
          disabled={!editable}
          onChange={(event) => setResumeId(event.target.value)}
          options={[
            { value: '', label: resumes.data?.length ? 'No resume' : 'No resumes uploaded yet' },
            ...(resumes.data ?? []).map((resume) => ({ value: resume.id, label: resume.filename })),
            ...(application.resume_id && !resumes.data?.some((resume) => resume.id === application.resume_id)
              ? [{ value: application.resume_id, label: application.resume_filename ?? 'Resume' }]
              : []),
          ]}
        />
        <TextAreaField
          label="Cover letter"
          rows={14}
          maxLength={10000}
          value={coverLetter}
          readOnly={!editable}
          onChange={(event) => setCoverLetter(event.target.value)}
        />
        {editable && (
          <div className={styles.actions}>
            <Button onClick={save} isLoading={saving} disabled={!changed}>
              Save changes
            </Button>
            <CopyButton text={coverLetter} label="Copy cover letter" />
          </div>
        )}
      </div>
    </Card>
  )
}

function AnswersCard({ application }: { application: Application }) {
  const missing = application.answers.filter((answer) => !answer.value)
  return (
    <Card title="Answers for the application form" description="Copied from your profile when the application was prepared.">
      {missing.length > 0 && (
        <Alert tone="warning">
          Not in your profile: {missing.map((answer) => answer.label).join(', ')}. Forms may ask for them;{' '}
          <Link to="/app/profile">add them to your profile</Link> to have them ready next time.
        </Alert>
      )}
      <dl className={styles.answers}>
        {application.answers
          .filter((answer) => answer.value)
          .map((answer) => (
            <div key={answer.key} className={styles.answer}>
              <div>
                <dt>{answer.label}</dt>
                <dd>{answer.value}</dd>
              </div>
              <CopyButton text={answer.value ?? ''} label={`Copy ${answer.label.toLowerCase()}`} iconOnly />
            </div>
          ))}
      </dl>
    </Card>
  )
}

function NotesCard({ application, onSaved }: { application: Application; onSaved: () => void }) {
  const [notes, setNotes] = useState(application.notes)
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  async function save() {
    setSaving(true)
    setError(null)
    try {
      await applicationsApi.update(application.id, { notes })
      onSaved()
    } catch (caught) {
      setError(describeError(caught))
    } finally {
      setSaving(false)
    }
  }
  return (
    <Card title="Notes" description="Private to you: recruiter names, interview dates, anything.">
      <div className={styles.stack}>
        {error && <Alert tone="danger">{error}</Alert>}
        <TextAreaField label="Notes" rows={4} maxLength={5000} value={notes} onChange={(event) => setNotes(event.target.value)} />
        <div>
          <Button variant="secondary" onClick={save} isLoading={saving} disabled={notes === application.notes}>
            Save notes
          </Button>
        </div>
      </div>
    </Card>
  )
}

interface NoteDialogProps {
  isOpen: boolean
  title: string
  description: string
  confirmLabel: string
  danger: boolean
  busy: boolean
  onClose: () => void
  onConfirm: (note: string | undefined) => void
}

function NoteDialog({ isOpen, title, description, confirmLabel, danger, busy, onClose, onConfirm }: NoteDialogProps) {
  const [note, setNote] = useState('')
  return (
    <Dialog
      isOpen={isOpen}
      onClose={onClose}
      title={title}
      description={description}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button variant={danger ? 'danger' : 'primary'} isLoading={busy} onClick={() => onConfirm(note.trim() || undefined)}>
            {confirmLabel}
          </Button>
        </>
      }
    >
      <TextField label="Note (optional)" maxLength={1000} value={note} onChange={(event) => setNote(event.target.value)} />
    </Dialog>
  )
}
