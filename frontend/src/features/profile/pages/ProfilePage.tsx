/**
 * The candidate profile: the facts JobPilot will use when it prepares
 * applications. Everything here is confirmed by the user, either typed in or
 * accepted from a resume (those fields are marked "From resume").
 */
import { BriefcaseBusiness, Plus } from 'lucide-react'
import { type FormEvent, useCallback, useState } from 'react'
import { Link } from 'react-router-dom'
import { Button } from '../../../components/ui/Button'
import { Dialog } from '../../../components/ui/Dialog'
import { Alert, Card, EmptyState, PageHeader } from '../../../components/ui/Feedback'
import { CheckboxField, TagListField, TextAreaField, TextField } from '../../../components/ui/FormField'
import { FullPageSpinner } from '../../../components/ui/Spinner'
import { ApiError, describeError } from '../../../lib/api/apiError'
import { useApiResource } from '../../../lib/hooks/useApiResource'
import { profileApi } from '../api/profileApi'
import { ProvenanceLabel } from '../components/ProvenanceLabel'
import type { Experience, ExperienceInput, Profile, ProfileFieldName, ProfileFields } from '../types'
import styles from './ProfilePage.module.css'

export function ProfilePage() {
  const loadProfile = useCallback((signal: AbortSignal) => profileApi.getProfile(signal), [])
  const profile = useApiResource(loadProfile)

  return (
    <>
      <PageHeader
        title="Profile"
        description="The facts JobPilot uses in applications. Only what you enter or confirm is ever used."
      />
      <div className={styles.layout}>
        {profile.errorMessage && !profile.data && (
          <Alert tone="danger" title="Could not load your profile">
            {profile.errorMessage}{' '}
            <Button variant="ghost" size="sm" onClick={profile.reload}>
              Retry
            </Button>
          </Alert>
        )}
        {!profile.data && !profile.errorMessage && <FullPageSpinner label="Loading your profile" />}
        {profile.data && <ProfileForm key={profile.data.updated_at ?? 'new'} profile={profile.data} />}
        <ExperienceSection />
      </div>
    </>
  )
}

/** Form state keeps every field as text; it is converted when saving. */
interface ProfileDraft {
  headline: string
  phone: string
  location: string
  linkedin_url: string
  github_url: string
  portfolio_url: string
  summary: string
  skills: string[]
  years_of_experience: string
  work_authorization: string
}

function toDraft(profile: ProfileFields): ProfileDraft {
  return {
    headline: profile.headline ?? '',
    phone: profile.phone ?? '',
    location: profile.location ?? '',
    linkedin_url: profile.linkedin_url ?? '',
    github_url: profile.github_url ?? '',
    portfolio_url: profile.portfolio_url ?? '',
    summary: profile.summary ?? '',
    skills: profile.skills,
    years_of_experience: profile.years_of_experience === null ? '' : String(profile.years_of_experience),
    work_authorization: profile.work_authorization ?? '',
  }
}

function fromDraft(draft: ProfileDraft): ProfileFields {
  const text = (value: string) => value.trim() || null
  return {
    headline: text(draft.headline),
    phone: text(draft.phone),
    location: text(draft.location),
    linkedin_url: text(draft.linkedin_url),
    github_url: text(draft.github_url),
    portfolio_url: text(draft.portfolio_url),
    summary: text(draft.summary),
    skills: draft.skills,
    years_of_experience: draft.years_of_experience.trim() === '' ? null : Number(draft.years_of_experience),
    work_authorization: text(draft.work_authorization),
  }
}

const URL_HINT = 'Full address, starting with https://'

function ProfileForm({ profile }: { profile: Profile }) {
  const [saved, setSaved] = useState<Profile>(profile)
  const [draft, setDraft] = useState<ProfileDraft>(() => toDraft(profile))
  const [fieldErrors, setFieldErrors] = useState<Partial<Record<ProfileFieldName, string>>>({})
  const [feedback, setFeedback] = useState<{ tone: 'success' | 'danger'; message: string } | null>(null)
  const [isSaving, setIsSaving] = useState(false)
  const hasChanges = JSON.stringify(fromDraft(draft)) !== JSON.stringify(fromDraft(toDraft(saved)))

  function update<Field extends keyof ProfileDraft>(field: Field, value: ProfileDraft[Field]) {
    setDraft((current) => ({ ...current, [field]: value }))
    setFeedback(null)
  }

  function labelFor(field: ProfileFieldName, text: string) {
    return <ProvenanceLabel text={text} provenance={saved.field_sources[field]} />
  }

  function textField(field: Exclude<keyof ProfileDraft, 'skills'>) {
    return {
      value: draft[field],
      error: fieldErrors[field],
      onChange: (event: { target: { value: string } }) => update(field, event.target.value),
    }
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setIsSaving(true)
    setFeedback(null)
    setFieldErrors({})
    try {
      const updated = await profileApi.updateProfile(fromDraft(draft))
      setSaved(updated)
      setDraft(toDraft(updated))
      setFeedback({ tone: 'success', message: 'Profile saved.' })
    } catch (error) {
      if (error instanceof ApiError) {
        const errors: Partial<Record<ProfileFieldName, string>> = {}
        for (const fieldError of error.fieldErrors) {
          const name = fieldError.field.split('.')[0] as ProfileFieldName
          errors[name] = fieldError.message
        }
        setFieldErrors(errors)
      }
      setFeedback({ tone: 'danger', message: describeError(error) })
    } finally {
      setIsSaving(false)
    }
  }

  return (
    <form className={styles.form} onSubmit={handleSubmit} noValidate>
      <Card title="About you" description="How you describe yourself to employers.">
        <div className={styles.fields}>
          <TextField
            label={labelFor('headline', 'Headline')}
            placeholder="Backend engineer, Python and APIs"
            maxLength={120}
            {...textField('headline')}
          />
          <TextField
            label={labelFor('location', 'Location')}
            placeholder="Hyderabad, India"
            maxLength={120}
            autoComplete="address-level2"
            {...textField('location')}
          />
          <TextField
            label={labelFor('phone', 'Phone')}
            type="tel"
            autoComplete="tel"
            maxLength={30}
            {...textField('phone')}
          />
          <TextField
            label={labelFor('years_of_experience', 'Years of experience')}
            type="number"
            inputMode="numeric"
            min={0}
            max={60}
            {...textField('years_of_experience')}
          />
          <div className={styles.wide}>
            <TextField
              label={labelFor('work_authorization', 'Work authorization')}
              placeholder="e.g. Indian citizen; needs sponsorship for the US"
              maxLength={200}
              {...textField('work_authorization')}
            />
          </div>
          <div className={styles.wide}>
            <TextAreaField
              label={labelFor('summary', 'Summary')}
              hint="A few sentences about your experience and what you are looking for."
              maxLength={2000}
              rows={5}
              {...textField('summary')}
            />
          </div>
        </div>
      </Card>

      <Card title="Links" description="Only add pages you are happy for employers to see.">
        <div className={styles.fields}>
          <TextField
            label={labelFor('linkedin_url', 'LinkedIn')}
            type="url"
            inputMode="url"
            placeholder="https://linkedin.com/in/your-name"
            hint={URL_HINT}
            {...textField('linkedin_url')}
          />
          <TextField
            label={labelFor('github_url', 'GitHub')}
            type="url"
            inputMode="url"
            placeholder="https://github.com/your-name"
            hint={URL_HINT}
            {...textField('github_url')}
          />
          <div className={styles.wide}>
            <TextField
              label={labelFor('portfolio_url', 'Portfolio or website')}
              type="url"
              inputMode="url"
              hint={URL_HINT}
              {...textField('portfolio_url')}
            />
          </div>
        </div>
      </Card>

      <Card
        title="Skills"
        description="Used to match you with jobs. Upload a resume to get suggestions you can accept."
      >
        <TagListField
          label={labelFor('skills', 'Skills')}
          hint="Type a skill and press Enter."
          placeholder="e.g. Python"
          values={draft.skills}
          error={fieldErrors.skills}
          onChange={(skills) => update('skills', skills)}
        />
        <p className={styles.experienceMeta}>
          <Link to="/app/resumes">Review suggestions from your resumes</Link>
        </p>
      </Card>

      <div className={styles.saveBar} aria-live="polite">
        {feedback ? (
          <div className={styles.saveStatus}>
            <Alert tone={feedback.tone}>{feedback.message}</Alert>
          </div>
        ) : (
          <span className={styles.saveStatus}>{hasChanges ? 'You have unsaved changes.' : 'All changes saved.'}</span>
        )}
        <Button type="submit" isLoading={isSaving} disabled={!hasChanges}>
          Save profile
        </Button>
      </div>
    </form>
  )
}

function formatMonth(month: string | null): string {
  if (!month) return 'Present'
  const [year, monthNumber] = month.split('-').map(Number)
  return new Intl.DateTimeFormat(undefined, { month: 'short', year: 'numeric' }).format(
    new Date(year, monthNumber - 1, 1),
  )
}

function ExperienceSection() {
  const loadExperiences = useCallback((signal: AbortSignal) => profileApi.listExperiences(signal), [])
  const experiences = useApiResource(loadExperiences)
  const [editing, setEditing] = useState<{ key: number; experience: Experience | null } | null>(null)
  const [toDelete, setToDelete] = useState<Experience | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  const [isDeleting, setIsDeleting] = useState(false)

  function openEditor(experience: Experience | null) {
    setEditing({ key: Date.now(), experience })
  }

  async function confirmDelete() {
    if (!toDelete) return
    setIsDeleting(true)
    setActionError(null)
    try {
      await profileApi.deleteExperience(toDelete.id)
      setToDelete(null)
      experiences.reload()
    } catch (error) {
      setActionError(describeError(error))
    } finally {
      setIsDeleting(false)
    }
  }

  return (
    <Card
      title="Work experience"
      description="Your roles, most recent first. JobPilot never adds or changes these on its own."
      actions={
        <Button variant="secondary" leadingIcon={<Plus />} onClick={() => openEditor(null)}>
          Add role
        </Button>
      }
    >
      {actionError && <Alert tone="danger">{actionError}</Alert>}
      {experiences.errorMessage && (
        <Alert tone="danger" title="Could not load your experience">
          {experiences.errorMessage}{' '}
          <Button variant="ghost" size="sm" onClick={experiences.reload}>
            Retry
          </Button>
        </Alert>
      )}
      {experiences.data && experiences.data.length === 0 && (
        <EmptyState
          icon={<BriefcaseBusiness />}
          title="No roles yet"
          description="Add your current and past roles so applications describe your experience accurately."
          action={<Button onClick={() => openEditor(null)}>Add your first role</Button>}
        />
      )}
      {experiences.data && experiences.data.length > 0 && (
        <ul className={styles.experienceList}>
          {experiences.data.map((experience) => (
            <li key={experience.id} className={styles.experienceItem}>
              <div className={styles.experienceText}>
                <p className={styles.experienceTitle}>
                  {experience.title} · {experience.company}
                </p>
                <p className={styles.experienceMeta}>
                  {formatMonth(experience.start_month)} – {formatMonth(experience.end_month)}
                  {experience.location ? ` · ${experience.location}` : ''}
                </p>
                {experience.description && <p className={styles.experienceDescription}>{experience.description}</p>}
              </div>
              <div className={styles.experienceActions}>
                <Button variant="secondary" size="sm" onClick={() => openEditor(experience)}>
                  Edit
                </Button>
                <Button variant="ghost" size="sm" onClick={() => setToDelete(experience)}>
                  Delete
                </Button>
              </div>
            </li>
          ))}
        </ul>
      )}

      {editing && (
        <ExperienceDialog
          key={editing.key}
          experience={editing.experience}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null)
            experiences.reload()
          }}
        />
      )}

      <Dialog
        isOpen={toDelete !== null}
        onClose={() => setToDelete(null)}
        title="Delete this role?"
        description={toDelete ? `${toDelete.title} at ${toDelete.company} will be removed from your profile.` : undefined}
        footer={
          <>
            <Button variant="secondary" onClick={() => setToDelete(null)}>
              Cancel
            </Button>
            <Button variant="danger" isLoading={isDeleting} onClick={confirmDelete}>
              Delete role
            </Button>
          </>
        }
      >
        <p className={styles.experienceMeta}>This cannot be undone.</p>
      </Dialog>
    </Card>
  )
}

type ExperienceFieldName = keyof ExperienceInput

function ExperienceDialog({
  experience,
  onClose,
  onSaved,
}: {
  experience: Experience | null
  onClose: () => void
  onSaved: () => void
}) {
  const [title, setTitle] = useState(experience?.title ?? '')
  const [company, setCompany] = useState(experience?.company ?? '')
  const [location, setLocation] = useState(experience?.location ?? '')
  const [startMonth, setStartMonth] = useState(experience?.start_month ?? '')
  const [endMonth, setEndMonth] = useState(experience?.end_month ?? '')
  const [isCurrent, setIsCurrent] = useState(experience ? experience.end_month === null : false)
  const [description, setDescription] = useState(experience?.description ?? '')
  const [fieldErrors, setFieldErrors] = useState<Partial<Record<ExperienceFieldName, string>>>({})
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const [isSaving, setIsSaving] = useState(false)

  function validate(): Partial<Record<ExperienceFieldName, string>> {
    const errors: Partial<Record<ExperienceFieldName, string>> = {}
    if (!title.trim()) errors.title = 'Enter your job title.'
    if (!company.trim()) errors.company = 'Enter the company.'
    if (!startMonth) errors.start_month = 'Choose when you started.'
    if (!isCurrent && !endMonth) errors.end_month = 'Choose when you left, or tick "I work here now".'
    if (!isCurrent && endMonth && startMonth && endMonth < startMonth) errors.end_month = 'End must be after start.'
    return errors
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const errors = validate()
    setFieldErrors(errors)
    if (Object.keys(errors).length > 0) return
    const input: ExperienceInput = {
      title: title.trim(),
      company: company.trim(),
      location: location.trim() || null,
      start_month: startMonth,
      end_month: isCurrent ? null : endMonth,
      description: description.trim() || null,
    }
    setIsSaving(true)
    setErrorMessage(null)
    try {
      if (experience) await profileApi.updateExperience(experience.id, input)
      else await profileApi.addExperience(input)
      onSaved()
    } catch (error) {
      setErrorMessage(describeError(error))
      setIsSaving(false)
    }
  }

  return (
    <Dialog
      isOpen
      onClose={onClose}
      title={experience ? 'Edit role' : 'Add role'}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" form="experience-form" isLoading={isSaving}>
            Save role
          </Button>
        </>
      }
    >
      <form id="experience-form" className={styles.dialogForm} onSubmit={handleSubmit} noValidate>
        {errorMessage && <Alert tone="danger">{errorMessage}</Alert>}
        <TextField label="Job title" required maxLength={120} value={title} error={fieldErrors.title} onChange={(e) => setTitle(e.target.value)} />
        <TextField label="Company" required maxLength={120} value={company} error={fieldErrors.company} onChange={(e) => setCompany(e.target.value)} />
        <TextField label="Location (optional)" maxLength={120} value={location} onChange={(e) => setLocation(e.target.value)} />
        <div className={styles.monthRow}>
          <TextField
            label="Started"
            type="month"
            required
            value={startMonth}
            error={fieldErrors.start_month}
            onChange={(e) => setStartMonth(e.target.value)}
          />
          <TextField
            label="Ended"
            type="month"
            value={isCurrent ? '' : endMonth}
            disabled={isCurrent}
            error={fieldErrors.end_month}
            onChange={(e) => setEndMonth(e.target.value)}
          />
        </div>
        <CheckboxField label="I work here now" checked={isCurrent} onChange={(e) => setIsCurrent(e.target.checked)} />
        <TextAreaField
          label="What you did (optional)"
          hint="Achievements and responsibilities, in your own words."
          maxLength={4000}
          rows={5}
          value={description}
          onChange={(e) => setDescription(e.target.value)}
        />
      </form>
    </Dialog>
  )
}
