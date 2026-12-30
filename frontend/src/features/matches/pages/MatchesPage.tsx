/**
 * Open jobs ranked by how well they fit the user. Scores are calculated on
 * the server from the user's confirmed profile and preferences; each card
 * shows the factors behind the score, and the job page explains it in full.
 */
import { Building2, MapPin, Target } from 'lucide-react'
import { useCallback } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Button } from '../../../components/ui/Button'
import tableStyles from '../../../components/ui/DataTable.module.css'
import { Alert, Badge, Card, EmptyState, PageHeader, type Tone } from '../../../components/ui/Feedback'
import { CheckboxField, SelectField } from '../../../components/ui/FormField'
import { Pagination } from '../../../components/ui/Pagination'
import { Spinner } from '../../../components/ui/Spinner'
import { formatDateTime } from '../../../lib/formatters'
import { useApiResource } from '../../../lib/hooks/useApiResource'
import { formatPostedAgo } from '../../jobs/jobFormatting'
import { matchesApi } from '../api/matchesApi'
import { MissingInputsAlert } from '../components/MissingInputsAlert'
import { ScoreBadge } from '../components/ScoreBadge'
import type { FactorStatus, MatchSummary } from '../types'
import styles from './MatchesPage.module.css'

const PAGE_SIZE = 20

const FACTOR_TONES: Record<FactorStatus, Tone> = {
  MATCH: 'success',
  PARTIAL: 'info',
  MISS: 'danger',
  UNKNOWN: 'neutral',
}
const FACTOR_SHORT: Record<FactorStatus, string> = {
  MATCH: 'yes',
  PARTIAL: 'partly',
  MISS: 'no',
  UNKNOWN: 'not stated',
}

export function MatchesPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const minScore = Number(searchParams.get('min')) || 0
  const includeIneligible = searchParams.get('all') === '1'
  const page = Math.max(1, Number(searchParams.get('page')) || 1)

  function updateParams(changes: Record<string, string>) {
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
  }

  const loadMatches = useCallback(
    (signal: AbortSignal) =>
      matchesApi.listMatches({ page, pageSize: PAGE_SIZE, minScore, includeIneligible }, signal),
    [page, minScore, includeIneligible],
  )
  const matches = useApiResource(loadMatches)
  const isFiltered = minScore > 0 || includeIneligible

  return (
    <>
      <PageHeader
        title="Matches"
        description="Open jobs ranked by how well they fit your profile and job preferences."
      />
      {matches.data && <MissingInputsAlert missing={matches.data.missing_inputs} />}
      <Card>
        <div className={styles.filters}>
          <SelectField
            label="Show"
            value={String(minScore)}
            onChange={(event) => updateParams({ min: event.target.value === '0' ? '' : event.target.value })}
            options={[
              { value: '0', label: 'All matches' },
              { value: '50', label: 'Fair fit or better (50+)' },
              { value: '75', label: 'Strong fit only (75+)' },
            ]}
          />
          <CheckboxField
            label="Include jobs that do not fit my preferences"
            description="For example a company you excluded, or on-site when you want remote."
            checked={includeIneligible}
            onChange={(event) => updateParams({ all: event.target.checked ? '1' : '' })}
          />
        </div>

        {matches.errorMessage && (
          <Alert tone="danger" title="Could not load your matches">
            {matches.errorMessage}{' '}
            <Button variant="ghost" size="sm" onClick={matches.reload}>
              Retry
            </Button>
          </Alert>
        )}

        {matches.isLoading && !matches.data ? (
          <div className={tableStyles.loadingRow}>
            <Spinner label="Calculating your matches" />
          </div>
        ) : matches.data && matches.data.items.length === 0 ? (
          isFiltered ? (
            <EmptyState
              icon={<Target />}
              title="No matches at this level"
              description="Try showing all matches."
              action={
                <Button variant="secondary" onClick={() => setSearchParams({}, { replace: true })}>
                  Show all matches
                </Button>
              }
            />
          ) : (
            <EmptyState
              icon={<Target />}
              title="No matches yet"
              description="Matches appear when there are open jobs that fit your preferences. Check the Jobs page for everything available."
              action={
                <Link className={styles.emptyLink} to="/app/jobs">
                  Browse all jobs
                </Link>
              }
            />
          )
        ) : (
          matches.data && (
            <>
              <ul className={styles.list} aria-busy={matches.isLoading}>
                {matches.data.items.map((match) => (
                  <MatchCard key={match.job.id} match={match} returnTo={searchParams.toString()} />
                ))}
              </ul>
              <Pagination
                page={page}
                pageSize={PAGE_SIZE}
                total={matches.data.total}
                onPageChange={(nextPage) => updateParams({ page: nextPage > 1 ? String(nextPage) : '' })}
              />
            </>
          )
        )}
        {matches.data?.computed_at && (
          <p className={styles.updated}>
            {matches.data.is_updating
              ? 'Updating your matches now; refresh in a moment for the latest.'
              : `Calculated ${formatDateTime(matches.data.computed_at)}. They update by themselves when your profile, preferences or the jobs change.`}
          </p>
        )}
      </Card>
    </>
  )
}

function MatchCard({ match, returnTo }: { match: MatchSummary; returnTo: string }) {
  const failedChecks = match.checks.filter((check) => check.status === 'FAIL')
  return (
    <li className={styles.card}>
      <ScoreBadge score={match.score} />
      <div className={styles.cardBody}>
        <h2 className={styles.title}>
          <Link
            to={`/app/jobs/${match.job.id}`}
            state={{ returnTo, fromPath: '/app/matches', fromLabel: 'Back to matches' }}
          >
            {match.job.title}
          </Link>
        </h2>
        <p className={styles.meta}>
          <span>
            <Building2 aria-hidden="true" />
            {match.job.company_name}
          </span>
          {match.job.location && (
            <span>
              <MapPin aria-hidden="true" />
              {match.job.location}
            </span>
          )}
          <span>{formatPostedAgo(match.job.posted_at)}</span>
        </p>
        <ul className={styles.factors} aria-label="Score factors">
          {match.factors.map((factor) => (
            <li key={factor.key} title={factor.reason}>
              <Badge tone={FACTOR_TONES[factor.status]}>
                {factor.label}: {FACTOR_SHORT[factor.status]}
              </Badge>
            </li>
          ))}
        </ul>
        {failedChecks.length > 0 && (
          <p className={styles.warning}>
            <strong>Does not fit your preferences:</strong> {failedChecks.map((check) => check.reason).join(' ')}
          </p>
        )}
      </div>
    </li>
  )
}
