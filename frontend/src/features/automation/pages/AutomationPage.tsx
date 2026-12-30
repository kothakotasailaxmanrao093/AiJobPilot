/**
 * The user's automation rules. Automation only prepares drafts from the best
 * matches once a day; approving and applying always stay with the user.
 */
import { type FormEvent, useCallback, useState } from 'react'
import { Link } from 'react-router-dom'
import { Button } from '../../../components/ui/Button'
import { Alert, Card, PageHeader } from '../../../components/ui/Feedback'
import { CheckboxField, TextField } from '../../../components/ui/FormField'
import { FullPageSpinner } from '../../../components/ui/Spinner'
import { describeError } from '../../../lib/api/apiError'
import { formatDateTime } from '../../../lib/formatters'
import { useApiResource } from '../../../lib/hooks/useApiResource'
import { useAuth } from '../../auth/context/authContext'
import { type AutomationSettings, automationApi } from '../api/automationApi'
import styles from './AutomationPage.module.css'

export function AutomationPage() {
  const loadSettings = useCallback((signal: AbortSignal) => automationApi.getSettings(signal), [])
  const settings = useApiResource(loadSettings)

  return (
    <>
      <PageHeader
        title="Automation"
        description="Let JobPilot prepare applications for your best matches each day. You still review, approve and apply yourself."
      />
      {settings.errorMessage && !settings.data && (
        <Alert tone="danger" title="Could not load your automation rules">
          {settings.errorMessage}{' '}
          <Button variant="ghost" size="sm" onClick={settings.reload}>
            Retry
          </Button>
        </Alert>
      )}
      {!settings.data && !settings.errorMessage && <FullPageSpinner label="Loading your automation rules" />}
      {settings.data && <AutomationForm initial={settings.data} />}
    </>
  )
}

function AutomationForm({ initial }: { initial: AutomationSettings }) {
  const { user } = useAuth()
  const [saved, setSaved] = useState(initial)
  const [enabled, setEnabled] = useState(initial.enabled)
  const [minScore, setMinScore] = useState(String(initial.min_score))
  const [dailyLimit, setDailyLimit] = useState(String(initial.daily_limit))
  const [errors, setErrors] = useState<{ minScore?: string; dailyLimit?: string }>({})
  const [feedback, setFeedback] = useState<{ tone: 'success' | 'danger'; message: string } | null>(null)
  const [isSaving, setIsSaving] = useState(false)

  function validate(): { min_score: number; daily_limit: number } | null {
    const score = Number(minScore)
    const limit = Number(dailyLimit)
    const found: typeof errors = {}
    if (!Number.isInteger(score) || score < initial.min_score_floor || score > 100) {
      found.minScore = `Enter a whole number from ${initial.min_score_floor} to 100.`
    }
    if (!Number.isInteger(limit) || limit < 1 || limit > initial.daily_limit_cap) {
      found.dailyLimit = `Enter a whole number from 1 to ${initial.daily_limit_cap}.`
    }
    setErrors(found)
    return Object.keys(found).length ? null : { min_score: score, daily_limit: limit }
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setFeedback(null)
    const values = validate()
    if (!values) return
    setIsSaving(true)
    try {
      const result = await automationApi.updateSettings({ enabled, ...values })
      setSaved(result)
      setFeedback({
        tone: 'success',
        message: result.enabled ? 'Saved. Automation is on.' : 'Saved. Automation is off.',
      })
    } catch (caught) {
      setFeedback({ tone: 'danger', message: describeError(caught) })
    } finally {
      setIsSaving(false)
    }
  }

  return (
    <div className={styles.layout}>
      <Card title="Your rules">
        <form className={styles.form} onSubmit={handleSubmit} noValidate>
          {feedback && <Alert tone={feedback.tone}>{feedback.message}</Alert>}
          <CheckboxField
            label="Prepare applications for me every day"
            description="Drafts appear under Applications with a notification. Nothing is sent to any employer."
            checked={enabled}
            onChange={(event) => setEnabled(event.target.checked)}
          />
          <div className={styles.numbers}>
            <TextField
              label="Minimum match score"
              hint={`Only jobs scoring this or more (${initial.min_score_floor}–100).`}
              type="number"
              inputMode="numeric"
              min={initial.min_score_floor}
              max={100}
              value={minScore}
              error={errors.minScore}
              onChange={(event) => setMinScore(event.target.value)}
            />
            <TextField
              label="Drafts per day"
              hint={`At most ${initial.daily_limit_cap}. Drafts wait in the Apply queue for you to submit.`}
              type="number"
              inputMode="numeric"
              min={1}
              max={initial.daily_limit_cap}
              value={dailyLimit}
              error={errors.dailyLimit}
              onChange={(event) => setDailyLimit(event.target.value)}
            />
          </div>
          <div className={styles.actions}>
            <Button type="submit" isLoading={isSaving}>
              Save rules
            </Button>
            {saved.updated_at && <span className={styles.savedAt}>Last saved {formatDateTime(saved.updated_at)}</span>}
          </div>
        </form>
      </Card>

      <Card title="How it works">
        <ol className={styles.explainer}>
          <li>Once a day{user ? `, on ${user.timezone} time,` : ''} JobPilot refreshes your matches.</li>
          <li>
            For the best eligible jobs at or above your minimum score that you have not started, it prepares a draft:
            your default resume, a cover letter from your profile, and your saved answers.
          </li>
          <li>
            You review each draft in <Link to="/app/applications">Applications</Link>, approve it, and apply on the
            company's own site.
          </li>
        </ol>
        <p className={styles.note}>
          JobPilot never submits an application, never invents experience, and never signs in to a job site for you.
        </p>
      </Card>
    </div>
  )
}
