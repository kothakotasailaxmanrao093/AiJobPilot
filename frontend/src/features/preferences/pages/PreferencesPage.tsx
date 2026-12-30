/**
 * What kind of jobs to look for. Matching uses these. Automatic drafts are a
 * separate opt-in (see AutomationPage); nothing here applies for anything.
 */
import { type FormEvent, useCallback, useState } from 'react'
import { Button } from '../../../components/ui/Button'
import { Alert, Card, PageHeader } from '../../../components/ui/Feedback'
import { CheckboxField, SelectField, TagListField, TextField } from '../../../components/ui/FormField'
import { FullPageSpinner } from '../../../components/ui/Spinner'
import { describeError } from '../../../lib/api/apiError'
import { formatDateTime } from '../../../lib/formatters'
import { useApiResource } from '../../../lib/hooks/useApiResource'
import { preferencesApi } from '../api/preferencesApi'
import type { EmploymentType, Preferences, PreferencesInput, WorkplacePreference } from '../types'
import styles from './PreferencesPage.module.css'

const WORKPLACE_OPTIONS: Array<{ value: WorkplacePreference; label: string }> = [
  { value: 'ANY', label: 'Remote, hybrid or on-site' },
  { value: 'HYBRID_OR_REMOTE', label: 'Hybrid or remote' },
  { value: 'REMOTE_ONLY', label: 'Remote only' },
]

const EMPLOYMENT_OPTIONS: Array<{ value: EmploymentType; label: string }> = [
  { value: 'FULL_TIME', label: 'Full-time' },
  { value: 'PART_TIME', label: 'Part-time' },
  { value: 'CONTRACT', label: 'Contract' },
  { value: 'INTERNSHIP', label: 'Internship' },
]

const CURRENCY_OPTIONS = ['INR', 'USD', 'EUR', 'GBP', 'CAD', 'AUD', 'SGD', 'AED'].map((code) => ({
  value: code,
  label: code,
}))

export function PreferencesPage() {
  const loadPreferences = useCallback((signal: AbortSignal) => preferencesApi.getPreferences(signal), [])
  const preferences = useApiResource(loadPreferences)

  return (
    <>
      <PageHeader
        title="Job preferences"
        description="Tell JobPilot what to look for. These guide matching; they never apply for anything on their own."
      />
      {preferences.errorMessage && !preferences.data && (
        <Alert tone="danger" title="Could not load your preferences">
          {preferences.errorMessage}{' '}
          <Button variant="ghost" size="sm" onClick={preferences.reload}>
            Retry
          </Button>
        </Alert>
      )}
      {!preferences.data && !preferences.errorMessage && <FullPageSpinner label="Loading your preferences" />}
      {preferences.data && <PreferencesForm initial={preferences.data} />}
    </>
  )
}

function PreferencesForm({ initial }: { initial: Preferences }) {
  const [saved, setSaved] = useState<Preferences>(initial)
  const [desiredTitles, setDesiredTitles] = useState(initial.desired_titles)
  const [locations, setLocations] = useState(initial.locations)
  const [workplace, setWorkplace] = useState<WorkplacePreference>(initial.workplace)
  const [employmentTypes, setEmploymentTypes] = useState<EmploymentType[]>(initial.employment_types)
  const [minimumSalary, setMinimumSalary] = useState(initial.minimum_salary?.toString() ?? '')
  const [currency, setCurrency] = useState(initial.salary_currency ?? 'INR')
  const [excludedCompanies, setExcludedCompanies] = useState(initial.excluded_companies)
  const [employmentError, setEmploymentError] = useState<string | null>(null)
  const [feedback, setFeedback] = useState<{ tone: 'success' | 'danger'; message: string } | null>(null)
  const [isSaving, setIsSaving] = useState(false)

  function toggleEmploymentType(type: EmploymentType, isChecked: boolean) {
    setEmploymentTypes((current) =>
      isChecked ? [...current, type] : current.filter((existing) => existing !== type),
    )
    setEmploymentError(null)
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setFeedback(null)
    if (employmentTypes.length === 0) {
      setEmploymentError('Choose at least one type of work.')
      return
    }
    const salary = minimumSalary.trim() === '' ? null : Number(minimumSalary)
    const input: PreferencesInput = {
      desired_titles: desiredTitles,
      locations,
      workplace,
      // Keep the order the options are shown in.
      employment_types: EMPLOYMENT_OPTIONS.map((option) => option.value).filter((type) =>
        employmentTypes.includes(type),
      ),
      minimum_salary: salary,
      salary_currency: salary === null ? null : currency,
      excluded_companies: excludedCompanies,
    }
    setIsSaving(true)
    try {
      setSaved(await preferencesApi.updatePreferences(input))
      setFeedback({ tone: 'success', message: 'Preferences saved.' })
    } catch (error) {
      setFeedback({ tone: 'danger', message: describeError(error) })
    } finally {
      setIsSaving(false)
    }
  }

  return (
    <form className={styles.form} onSubmit={handleSubmit} noValidate>
      <Card title="Roles and places">
        <div className={styles.fields}>
          <TagListField
            label="Job titles"
            hint="Press Enter after each title."
            placeholder="e.g. Backend Engineer"
            values={desiredTitles}
            maxItems={20}
            maxLength={100}
            onChange={setDesiredTitles}
          />
          <TagListField
            label="Locations"
            hint="Cities or countries. Press Enter after each."
            placeholder="e.g. Bengaluru"
            values={locations}
            maxItems={20}
            maxLength={100}
            onChange={setLocations}
          />
          <SelectField
            label="Workplace"
            value={workplace}
            options={WORKPLACE_OPTIONS}
            onChange={(event) => setWorkplace(event.target.value as WorkplacePreference)}
          />
          <fieldset className={styles.fieldset}>
            <legend className={styles.legend}>Type of work</legend>
            <div className={styles.choiceGrid}>
              {EMPLOYMENT_OPTIONS.map((option) => (
                <CheckboxField
                  key={option.value}
                  label={option.label}
                  checked={employmentTypes.includes(option.value)}
                  onChange={(event) => toggleEmploymentType(option.value, event.target.checked)}
                />
              ))}
            </div>
            {employmentError && (
              <p className={styles.fieldError} role="alert">
                {employmentError}
              </p>
            )}
          </fieldset>
        </div>
      </Card>

      <Card title="Pay and exclusions">
        <div className={styles.fields}>
          <div className={styles.salaryRow}>
            <TextField
              label="Minimum yearly salary (optional)"
              type="number"
              inputMode="numeric"
              min={0}
              value={minimumSalary}
              onChange={(event) => setMinimumSalary(event.target.value)}
            />
            <SelectField
              label="Currency"
              value={currency}
              options={CURRENCY_OPTIONS}
              onChange={(event) => setCurrency(event.target.value)}
            />
          </div>
          <TagListField
            label="Companies to skip"
            hint="JobPilot will never suggest jobs at these companies."
            placeholder="e.g. Current employer"
            values={excludedCompanies}
            maxItems={50}
            maxLength={100}
            onChange={setExcludedCompanies}
          />
        </div>
      </Card>

      {feedback && <Alert tone={feedback.tone}>{feedback.message}</Alert>}
      <div className={styles.saveRow}>
        <span className={styles.saveStatus}>
          {saved.updated_at ? `Last saved ${formatDateTime(saved.updated_at)}` : 'Not saved yet. These are the defaults.'}
        </span>
        <Button type="submit" isLoading={isSaving}>
          Save preferences
        </Button>
      </div>
    </form>
  )
}
