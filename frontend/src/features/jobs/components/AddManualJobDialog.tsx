/**
 * "Add a job by link": for a job seen on a site JobPilot cannot read
 * (LinkedIn, Naukri, a company careers page). The user pastes the link and
 * copies the details in themselves; JobPilot stores the link but never opens
 * it. The job is then matched against their profile, can be prepared like
 * any other job, and is visible only to them.
 */
import { type FormEvent, useState } from 'react'
import { Button } from '../../../components/ui/Button'
import { Dialog } from '../../../components/ui/Dialog'
import { Alert } from '../../../components/ui/Feedback'
import { SelectField, TextAreaField, TextField } from '../../../components/ui/FormField'
import { ApiError, describeError } from '../../../lib/api/apiError'
import { jobsApi } from '../api/jobsApi'
import { EMPLOYMENT_LABELS, isWebAddress } from '../jobFormatting'
import type { JobDetail, JobEmploymentType, Workplace } from '../types'
import styles from './AddManualJobDialog.module.css'

const DESCRIPTION_MAX = 15000
type FieldName = 'url' | 'title' | 'company_name' | 'location' | 'description'
const FIELDS: FieldName[] = ['url', 'title', 'company_name', 'location', 'description']

interface AddManualJobDialogProps {
  isOpen: boolean
  onClose: () => void
  onAdded: (job: JobDetail) => void
}

export function AddManualJobDialog({ isOpen, onClose, onAdded }: AddManualJobDialogProps) {
  const [url, setUrl] = useState('')
  const [title, setTitle] = useState('')
  const [companyName, setCompanyName] = useState('')
  const [location, setLocation] = useState('')
  const [workplace, setWorkplace] = useState<Workplace>('UNKNOWN')
  const [employmentType, setEmploymentType] = useState<JobEmploymentType | ''>('')
  const [description, setDescription] = useState('')
  const [fieldErrors, setFieldErrors] = useState<Partial<Record<FieldName, string>>>({})
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setErrorMessage(null)
    if (!isWebAddress(url)) {
      setFieldErrors({ url: 'Paste the full link to the job, starting with https://.' })
      return
    }
    setFieldErrors({})
    setIsSubmitting(true)
    try {
      onAdded(
        await jobsApi.addManualJob({
          url: url.trim(),
          title: title.trim(),
          company_name: companyName.trim(),
          location: location.trim() || null,
          workplace,
          employment_type: employmentType || null,
          description: description.trim(),
        }),
      )
    } catch (error) {
      const errors: Partial<Record<FieldName, string>> = {}
      if (error instanceof ApiError) {
        for (const field of FIELDS) {
          const message = error.messageForField(field)
          if (message) errors[field] = message
        }
      }
      if (Object.keys(errors).length > 0) setFieldErrors(errors)
      else setErrorMessage(describeError(error))
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <Dialog
      isOpen={isOpen}
      onClose={onClose}
      title="Add a job by link"
      description="Found a job on LinkedIn, Naukri or a company website? Paste its link and copy in the details. JobPilot matches it to your profile and can prepare your application. Only you can see it."
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button
            type="submit"
            form="add-manual-job-form"
            isLoading={isSubmitting}
            disabled={!url.trim() || !title.trim() || !companyName.trim()}
          >
            Add job
          </Button>
        </>
      }
    >
      <form id="add-manual-job-form" className={styles.form} onSubmit={handleSubmit} noValidate>
        {errorMessage && <Alert tone="danger">{errorMessage}</Alert>}
        <TextField
          label="Job link"
          hint="JobPilot saves the link for you to open later. It does not visit the page."
          type="url"
          inputMode="url"
          placeholder="https://www.linkedin.com/jobs/view/…"
          autoComplete="off"
          spellCheck={false}
          required
          maxLength={2000}
          value={url}
          error={fieldErrors.url}
          onChange={(event) => setUrl(event.target.value)}
        />
        <div className={styles.row}>
          <TextField
            label="Job title"
            required
            maxLength={200}
            value={title}
            error={fieldErrors.title}
            onChange={(event) => setTitle(event.target.value)}
          />
          <TextField
            label="Company"
            required
            maxLength={120}
            value={companyName}
            error={fieldErrors.company_name}
            onChange={(event) => setCompanyName(event.target.value)}
          />
        </div>
        <div className={styles.row}>
          <TextField
            label="Location (optional)"
            placeholder="Bengaluru, India"
            maxLength={200}
            value={location}
            error={fieldErrors.location}
            onChange={(event) => setLocation(event.target.value)}
          />
          <SelectField
            label="Workplace"
            value={workplace}
            onChange={(event) => setWorkplace(event.target.value as Workplace)}
            options={[
              { value: 'UNKNOWN', label: 'Not stated' },
              { value: 'REMOTE', label: 'Remote' },
              { value: 'HYBRID', label: 'Hybrid' },
              { value: 'ONSITE', label: 'On-site' },
            ]}
          />
          <SelectField
            label="Job type"
            value={employmentType}
            onChange={(event) => setEmploymentType(event.target.value as JobEmploymentType | '')}
            options={[
              { value: '', label: 'Not stated' },
              ...Object.entries(EMPLOYMENT_LABELS).map(([value, label]) => ({ value, label })),
            ]}
          />
        </div>
        <TextAreaField
          label="Job description (optional, recommended)"
          hint="Paste the description: the skills and years of experience in it are what your match score is based on."
          rows={5}
          maxLength={DESCRIPTION_MAX}
          value={description}
          error={fieldErrors.description}
          onChange={(event) => setDescription(event.target.value)}
        />
      </form>
    </Dialog>
  )
}
