/**
 * Resume manager: upload PDF/DOCX files, download them, pick the default,
 * delete them, and review what JobPilot found in each one. Findings are only
 * suggestions; the user chooses which to add to their profile.
 */
import { FileText, UploadCloud } from 'lucide-react'
import { type ChangeEvent, type DragEvent, useCallback, useRef, useState } from 'react'
import { Button } from '../../../components/ui/Button'
import { Dialog } from '../../../components/ui/Dialog'
import { Alert, Badge, Card, PageHeader } from '../../../components/ui/Feedback'
import { CheckboxField } from '../../../components/ui/FormField'
import { Spinner } from '../../../components/ui/Spinner'
import { describeError } from '../../../lib/api/apiError'
import { formatDate } from '../../../lib/formatters'
import { useApiResource } from '../../../lib/hooks/useApiResource'
import { profileApi } from '../../profile/api/profileApi'
import { RESUME_ACCEPT, RESUME_MAX_COUNT, resumesApi } from '../api/resumesApi'
import { SUGGESTION_LABELS, buildSuggestionRows, findFileProblem, formatFileSize } from '../resumeHelpers'
import type { Resume, SuggestionField } from '../types'
import styles from './ResumesPage.module.css'

type Feedback = { tone: 'success' | 'danger' | 'warning'; message: string }

export function ResumesPage() {
  const loadResumes = useCallback((signal: AbortSignal) => resumesApi.listResumes(signal), [])
  const resumes = useApiResource(loadResumes)
  const [feedback, setFeedback] = useState<Feedback | null>(null)
  const [isUploading, setIsUploading] = useState(false)
  const [isDragging, setIsDragging] = useState(false)
  const [reviewing, setReviewing] = useState<{ resumeId: string; justUploaded: boolean } | null>(null)
  const [toDelete, setToDelete] = useState<Resume | null>(null)
  const [busyId, setBusyId] = useState<string | null>(null)
  const fileInputRef = useRef<HTMLInputElement>(null)
  const count = resumes.data?.length ?? 0

  async function upload(file: File) {
    setFeedback(null)
    const problem = findFileProblem(file, count)
    if (problem) {
      setFeedback({ tone: 'danger', message: problem })
      return
    }
    setIsUploading(true)
    try {
      const created = await resumesApi.uploadResume(file)
      resumes.reload()
      if (created.status === 'PARSED') {
        setReviewing({ resumeId: created.id, justUploaded: true })
      } else {
        setFeedback({
          tone: 'warning',
          message: `${created.filename} was saved, but no text could be read: ${created.parse_error ?? ''}`,
        })
      }
    } catch (error) {
      setFeedback({ tone: 'danger', message: describeError(error) })
    } finally {
      setIsUploading(false)
    }
  }

  function handleFileChosen(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    event.target.value = '' // allow choosing the same file again
    if (file) void upload(file)
  }

  function handleDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault()
    setIsDragging(false)
    const file = event.dataTransfer.files[0]
    if (file) void upload(file)
  }

  async function runAction(resume: Resume, action: () => Promise<unknown>, success: string) {
    setBusyId(resume.id)
    setFeedback(null)
    try {
      await action()
      setFeedback({ tone: 'success', message: success })
      resumes.reload()
    } catch (error) {
      setFeedback({ tone: 'danger', message: describeError(error) })
    } finally {
      setBusyId(null)
    }
  }

  async function download(resume: Resume) {
    setBusyId(resume.id)
    try {
      const blob = await resumesApi.downloadResume(resume.id)
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = resume.filename
      link.click()
      setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch (error) {
      setFeedback({ tone: 'danger', message: describeError(error) })
    } finally {
      setBusyId(null)
    }
  }

  return (
    <>
      <PageHeader
        title="Resumes"
        description={`Keep up to ${RESUME_MAX_COUNT} versions. Your default resume is the one used in applications.`}
      />
      <div className={styles.layout}>
        <Card>
          <div
            className={[styles.dropZone, isDragging && styles.dropZoneActive].filter(Boolean).join(' ')}
            onDragOver={(event) => {
              event.preventDefault()
              setIsDragging(true)
            }}
            onDragLeave={() => setIsDragging(false)}
            onDrop={handleDrop}
          >
            {isUploading ? (
              <Spinner label="Uploading and reading your resume" />
            ) : (
              <UploadCloud className={styles.dropIcon} aria-hidden="true" />
            )}
            <p className={styles.dropTitle}>{isUploading ? 'Reading your resume…' : 'Upload a resume'}</p>
            <p className={styles.dropHint}>PDF or Word (.docx), up to 5 MB. Drag a file here or choose one.</p>
            <input
              ref={fileInputRef}
              type="file"
              accept={RESUME_ACCEPT}
              hidden
              onChange={handleFileChosen}
              data-testid="resume-file-input"
            />
            <Button
              leadingIcon={<UploadCloud />}
              isLoading={isUploading}
              disabled={count >= RESUME_MAX_COUNT}
              onClick={() => fileInputRef.current?.click()}
            >
              Choose file
            </Button>
          </div>
        </Card>

        {feedback && <Alert tone={feedback.tone}>{feedback.message}</Alert>}

        <Card title="Your resumes" description={resumes.data ? `${count} of ${RESUME_MAX_COUNT}` : undefined}>
          {resumes.errorMessage && (
            <Alert tone="danger" title="Could not load your resumes">
              {resumes.errorMessage}{' '}
              <Button variant="ghost" size="sm" onClick={resumes.reload}>
                Retry
              </Button>
            </Alert>
          )}
          {!resumes.data && !resumes.errorMessage && <Spinner label="Loading your resumes" />}
          {resumes.data && resumes.data.length === 0 && (
            <p className={styles.note}>No resumes yet. Upload one above to get profile suggestions.</p>
          )}
          {resumes.data && resumes.data.length > 0 && (
            <ul className={styles.list}>
              {resumes.data.map((resume) => (
                <li key={resume.id} className={styles.item}>
                  <div className={styles.itemMain}>
                    <FileText className={styles.fileIcon} aria-hidden="true" />
                    <div className={styles.itemText}>
                      <p className={styles.fileName}>{resume.filename}</p>
                      <p className={styles.meta}>
                        <span>
                          {resume.kind} · {formatFileSize(resume.size_bytes)} · {formatDate(resume.created_at)}
                        </span>
                        {resume.is_default && <Badge tone="success">Default</Badge>}
                        {resume.status === 'PARSE_FAILED' && <Badge tone="warning">Text not readable</Badge>}
                      </p>
                      {resume.parse_error && <p className={styles.parseError}>{resume.parse_error}</p>}
                    </div>
                  </div>
                  <div className={styles.actions}>
                    {resume.status === 'PARSED' && (
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={() => setReviewing({ resumeId: resume.id, justUploaded: false })}
                      >
                        Review suggestions
                      </Button>
                    )}
                    <Button variant="secondary" size="sm" disabled={busyId === resume.id} onClick={() => download(resume)}>
                      Download
                    </Button>
                    {!resume.is_default && (
                      <Button
                        variant="ghost"
                        size="sm"
                        isLoading={busyId === resume.id}
                        onClick={() =>
                          runAction(resume, () => resumesApi.makeDefault(resume.id), `${resume.filename} is now your default.`)
                        }
                      >
                        Make default
                      </Button>
                    )}
                    <Button variant="ghost" size="sm" onClick={() => setToDelete(resume)}>
                      Delete
                    </Button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>

      {reviewing && (
        <ReviewSuggestionsDialog
          key={reviewing.resumeId}
          resumeId={reviewing.resumeId}
          justUploaded={reviewing.justUploaded}
          onClose={() => setReviewing(null)}
          onApplied={(message) => {
            setReviewing(null)
            setFeedback({ tone: 'success', message })
          }}
        />
      )}

      <Dialog
        isOpen={toDelete !== null}
        onClose={() => setToDelete(null)}
        title="Delete this resume?"
        description={toDelete ? `${toDelete.filename} will be permanently deleted.` : undefined}
        footer={
          <>
            <Button variant="secondary" onClick={() => setToDelete(null)}>
              Cancel
            </Button>
            <Button
              variant="danger"
              isLoading={toDelete !== null && busyId === toDelete.id}
              onClick={async () => {
                if (!toDelete) return
                const target = toDelete
                await runAction(target, () => resumesApi.deleteResume(target.id), `${target.filename} was deleted.`)
                setToDelete(null)
              }}
            >
              Delete resume
            </Button>
          </>
        }
      >
        <p className={styles.note}>
          Values you already added to your profile from it stay in your profile.
        </p>
      </Dialog>
    </>
  )
}

function ReviewSuggestionsDialog({
  resumeId,
  justUploaded,
  onClose,
  onApplied,
}: {
  resumeId: string
  justUploaded: boolean
  onClose: () => void
  onApplied: (message: string) => void
}) {
  const loadReview = useCallback(
    async (signal: AbortSignal) => {
      const [resume, profile] = await Promise.all([
        resumesApi.getResume(resumeId, signal),
        profileApi.getProfile(signal),
      ])
      return { resume, rows: buildSuggestionRows(resume, profile) }
    },
    [resumeId],
  )
  const review = useApiResource(loadReview)
  const [unchecked, setUnchecked] = useState<Set<SuggestionField>>(new Set())
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const [isApplying, setIsApplying] = useState(false)

  const usefulRows = review.data?.rows.filter((row) => !row.isRedundant) ?? []
  const selected = usefulRows.filter((row) => !unchecked.has(row.field)).map((row) => row.field)

  function toggle(field: SuggestionField, isChecked: boolean) {
    setUnchecked((current) => {
      const next = new Set(current)
      if (isChecked) next.delete(field)
      else next.add(field)
      return next
    })
  }

  async function apply() {
    setIsApplying(true)
    setErrorMessage(null)
    try {
      await resumesApi.applySuggestions(resumeId, selected)
      onApplied(`Added ${selected.length === 1 ? '1 item' : `${selected.length} items`} to your profile.`)
    } catch (error) {
      setErrorMessage(describeError(error))
      setIsApplying(false)
    }
  }

  return (
    <Dialog
      isOpen
      onClose={onClose}
      title={justUploaded ? 'Resume uploaded' : 'Suggestions from your resume'}
      description="We found these in the file. Tick what is correct; only ticked items are added to your profile."
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            {usefulRows.length > 0 ? 'Not now' : 'Close'}
          </Button>
          {usefulRows.length > 0 && (
            <Button isLoading={isApplying} disabled={selected.length === 0} onClick={apply}>
              Add to profile
            </Button>
          )}
        </>
      }
    >
      <div className={styles.reviewBody}>
        {errorMessage && <Alert tone="danger">{errorMessage}</Alert>}
        {review.errorMessage && <Alert tone="danger">{review.errorMessage}</Alert>}
        {!review.data && !review.errorMessage && <Spinner label="Loading suggestions" />}
        {review.data && usefulRows.length === 0 && (
          <Alert tone="info">
            Nothing new to add: your profile already has everything we could find in this file.
          </Alert>
        )}
        {usefulRows.length > 0 && (
          <ul className={styles.suggestionList}>
            {usefulRows.map((row) => (
              <li key={row.field}>
                <CheckboxField
                  label={SUGGESTION_LABELS[row.field]}
                  description={
                    <>
                      {row.value}
                      {row.current && row.field !== 'skills' && (
                        <span className={styles.current}>Replaces: {row.current}</span>
                      )}
                      {row.current && row.field === 'skills' && <span className={styles.current}>{row.current}</span>}
                    </>
                  }
                  checked={!unchecked.has(row.field)}
                  onChange={(event) => toggle(row.field, event.target.checked)}
                />
              </li>
            ))}
          </ul>
        )}
        {review.data && (
          <>
            <p className={styles.note}>
              Job history is not guessed from the file. Add your roles on the Profile page.
            </p>
            <details className={styles.textPreview}>
              <summary>Text we read from this file</summary>
              <pre>{review.data.resume.text_preview}</pre>
              {review.data.resume.text_length > review.data.resume.text_preview.length && (
                <p className={styles.note}>Showing the beginning of the text.</p>
              )}
            </details>
          </>
        )}
      </div>
    </Dialog>
  )
}
