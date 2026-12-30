/**
 * Signed-in home.
 *
 * Shows only real data. The setup checklist reflects what is actually saved
 * (from /profile/onboarding-status) and the jobs count is the real total
 * from /jobs, best matches come from /matches and application numbers come
 * from /dashboard/summary. There are no placeholder numbers.
 */
import { Briefcase, CheckCircle2, Circle, ShieldCheck } from 'lucide-react'
import { useCallback } from 'react'
import { Link } from 'react-router-dom'
import { Alert, Card, PageHeader } from '../../../components/ui/Feedback'
import { formatDate } from '../../../lib/formatters'
import { useApiResource } from '../../../lib/hooks/useApiResource'
import { useAuth } from '../../auth/context/authContext'
import { automationApi } from '../../automation/api/automationApi'
import { jobsApi } from '../../jobs/api/jobsApi'
import { matchesApi } from '../../matches/api/matchesApi'
import { ScoreBadge } from '../../matches/components/ScoreBadge'
import { profileApi } from '../../profile/api/profileApi'
import { dashboardApi } from '../api/dashboardApi'
import { WeeklyAppliedChart } from '../components/WeeklyAppliedChart'
import styles from './DashboardPage.module.css'

interface SetupStep {
  title: string
  description: string
  isDone: boolean
  link?: string
}

export function DashboardPage() {
  const { user } = useAuth()
  const loadStatus = useCallback((signal: AbortSignal) => profileApi.getOnboardingStatus(signal), [])
  const status = useApiResource(loadStatus)
  // Only the total is needed; page_size=1 keeps the response tiny.
  const loadJobCount = useCallback((signal: AbortSignal) => jobsApi.searchJobs({ page: 1, pageSize: 1 }, signal), [])
  const jobCount = useApiResource(loadJobCount)
  const loadTopMatches = useCallback((signal: AbortSignal) => matchesApi.listMatches({ page: 1, pageSize: 3 }, signal), [])
  const topMatches = useApiResource(loadTopMatches)
  const loadSummary = useCallback((signal: AbortSignal) => dashboardApi.getSummary(signal), [])
  const summary = useApiResource(loadSummary)
  const loadAutomation = useCallback((signal: AbortSignal) => automationApi.getSettings(signal), [])
  const automation = useApiResource(loadAutomation)
  if (!user) return null
  const firstName = user.full_name.split(/\s+/)[0]
  const progress = status.data

  const setupSteps: SetupStep[] = [
    {
      title: 'Create your account',
      description: `Signed up on ${formatDate(user.created_at)}.`,
      isDone: true,
    },
    {
      title: 'Confirm your timezone',
      description: `Daily automation will run on ${user.timezone} time.`,
      isDone: true,
      link: '/app/account',
    },
    {
      title: 'Build your profile',
      description: 'A headline, your location and your skills.',
      isDone: progress?.has_profile_basics ?? false,
      link: '/app/profile',
    },
    {
      title: 'Add your work experience',
      description: progress?.experience_count
        ? `${progress.experience_count} ${progress.experience_count === 1 ? 'role' : 'roles'} added.`
        : 'Your current and past roles, in your own words.',
      isDone: (progress?.experience_count ?? 0) > 0,
      link: '/app/profile',
    },
    {
      title: 'Upload your resume',
      description: progress?.resume_count
        ? `${progress.resume_count} uploaded. Review its suggestions any time.`
        : 'We read it and suggest profile details; you choose what to keep.',
      isDone: (progress?.resume_count ?? 0) > 0,
      link: '/app/resumes',
    },
    {
      title: 'Set your job preferences',
      description: 'Titles, locations, type of work and minimum pay.',
      isDone: progress?.has_preferences ?? false,
      link: '/app/preferences',
    },
    {
      title: 'See your matches',
      description: 'Open jobs ranked by fit, with the reasons for every score.',
      isDone: (topMatches.data?.total ?? 0) > 0,
      link: '/app/matches',
    },
    {
      title: 'Set automation rules',
      description: automation.data?.enabled
        ? `On: up to ${automation.data.daily_limit} drafts a day for jobs scoring ${automation.data.min_score} or more.`
        : 'Optional. Daily drafts for your best matches; you still approve and apply.',
      isDone: automation.data?.enabled ?? false,
      link: '/app/automation',
    },
  ]

  return (
    <>
      <PageHeader title={`Welcome, ${firstName}`} description="Here is where your job search setup stands." />
      <Card title="Your applications" className={styles.activityCard}>
        {summary.errorMessage ? (
          <Alert tone="warning">Could not load your numbers: {summary.errorMessage}</Alert>
        ) : summary.data ? (
          <div className={styles.activity}>
            <ul className={styles.tiles}>
              <li className={styles.tile}>
                <span className={styles.tileLabel}>To do</span>
                <strong className={styles.tileValue}>{summary.data.applications_to_do}</strong>
                <Link to="/app/applications">Drafts and ready to apply</Link>
              </li>
              <li className={styles.tile}>
                <span className={styles.tileLabel}>Applied, last 30 days</span>
                <strong className={styles.tileValue}>{summary.data.applied_last_30_days}</strong>
                <span>{summary.data.applied_total} in total</span>
              </li>
              <li className={styles.tile}>
                <span className={styles.tileLabel}>Response rate</span>
                <strong className={styles.tileValue}>{summary.data.response_rate === null ? '–' : `${Math.round(summary.data.response_rate * 100)}%`}</strong>
                <span>{summary.data.response_rate === null ? 'Nothing applied for yet' : 'Interview, offer or rejection'}</span>
              </li>
              <li className={styles.tile}>
                <span className={styles.tileLabel}>Strong matches</span>
                <strong className={styles.tileValue}>{summary.data.strong_matches}</strong>
                <Link to={`/app/matches?min=${summary.data.strong_score}`}>Score {summary.data.strong_score} or more</Link>
              </li>
            </ul>
            <WeeklyAppliedChart weeks={summary.data.submitted_per_week} />
          </div>
        ) : null}
      </Card>
      <div className={styles.grid}>
        <Card title="Get set up" description="Each step unlocks more of JobPilot." className={styles.setupCard}>
          {status.errorMessage && <Alert tone="warning">Could not check your progress: {status.errorMessage}</Alert>}
          <ol className={styles.steps}>
            {setupSteps.map((step) => (
              <li key={step.title} className={styles.step}>
                {step.isDone ? (
                  <CheckCircle2 className={styles.stepDone} aria-label="Done" />
                ) : (
                  <Circle className={styles.stepPending} aria-label="Not done" />
                )}
                <div className={styles.stepText}>
                  <p className={styles.stepTitle}>
                    {step.link ? <Link to={step.link}>{step.title}</Link> : step.title}
                  </p>
                  <p className={styles.stepDescription}>{step.description}</p>
                </div>
              </li>
            ))}
          </ol>
        </Card>

        <Card title="Your best matches">
          {topMatches.errorMessage ? (
            <Alert tone="warning">Could not load your matches: {topMatches.errorMessage}</Alert>
          ) : topMatches.data && topMatches.data.items.length === 0 ? (
            <p className={styles.mutedText}>No jobs fit your preferences yet.</p>
          ) : topMatches.data ? (
            <ol className={styles.topMatches}>
              {topMatches.data.items.map((match) => (
                <li key={match.job.id}>
                  <ScoreBadge score={match.score} />
                  <div>
                    <Link to={`/app/jobs/${match.job.id}`}>{match.job.title}</Link>
                    <p className={styles.mutedText}>{match.job.company_name}</p>
                  </div>
                </li>
              ))}
            </ol>
          ) : null}
          <Link className={styles.jobsLink} to="/app/matches">
            See all matches
          </Link>
        </Card>

        <Card title="Jobs">
          {jobCount.errorMessage ? (
            <Alert tone="warning">Could not load jobs: {jobCount.errorMessage}</Alert>
          ) : jobCount.data ? (
            <div className={styles.jobsSummary}>
              <Briefcase aria-hidden="true" />
              <p>
                {jobCount.data.total === 0 ? (
                  'No jobs yet. They appear once an admin adds company job boards.'
                ) : (
                  <>
                    <strong>{jobCount.data.total.toLocaleString()}</strong>{' '}
                    {jobCount.data.total === 1 ? 'open role' : 'open roles'} from the job boards added so far.
                  </>
                )}
              </p>
            </div>
          ) : null}
          <Link className={styles.jobsLink} to="/app/jobs">
            Browse jobs
          </Link>
        </Card>

        <Card title="Your account">
          <dl className={styles.facts}>
            <div>
              <dt>Email</dt>
              <dd>{user.email}</dd>
            </div>
            <div>
              <dt>Timezone</dt>
              <dd>{user.timezone}</dd>
            </div>
            <div>
              <dt>Member since</dt>
              <dd>{formatDate(user.created_at)}</dd>
            </div>
          </dl>
          <p className={styles.trustNote}>
            <ShieldCheck aria-hidden="true" />
            JobPilot never invents experience, and never bypasses a site's login or CAPTCHA.
          </p>
        </Card>
      </div>
    </>
  )
}
