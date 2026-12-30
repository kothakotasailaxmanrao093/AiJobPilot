/**
 * The user's applications, grouped by where they stand. JobPilot prepares
 * each one; the user approves it and applies on the company's own site.
 */
import { Send } from 'lucide-react'
import { useCallback } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Button } from '../../../components/ui/Button'
import tableStyles from '../../../components/ui/DataTable.module.css'
import { Alert, Badge, Card, EmptyState, PageHeader } from '../../../components/ui/Feedback'
import { Pagination } from '../../../components/ui/Pagination'
import { Spinner } from '../../../components/ui/Spinner'
import { formatDate } from '../../../lib/formatters'
import { useApiResource } from '../../../lib/hooks/useApiResource'
import { applicationsApi } from '../api/applicationsApi'
import { STATUS_GROUPS, STATUS_LABELS, STATUS_TONES, type StatusGroup } from '../statusPresentation'
import styles from './Applications.module.css'

const PAGE_SIZE = 20

export function ApplicationsPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const groupParam = searchParams.get('show') as StatusGroup | null
  const group: StatusGroup = groupParam && groupParam in STATUS_GROUPS ? groupParam : 'active'
  const page = Math.max(1, Number(searchParams.get('page')) || 1)

  const loadApplications = useCallback(
    (signal: AbortSignal) =>
      applicationsApi.listApplications({ page, pageSize: PAGE_SIZE, statuses: STATUS_GROUPS[group].statuses }, signal),
    [page, group],
  )
  const applications = useApiResource(loadApplications)

  return (
    <>
      <PageHeader
        title="Applications"
        description="JobPilot prepares each application from your profile. You approve it and apply on the company's site."
      />
      <Card>
        <div className={styles.tabs} role="group" aria-label="Show applications">
          {(Object.keys(STATUS_GROUPS) as StatusGroup[]).map((key) => (
            <Button
              key={key}
              size="sm"
              variant={key === group ? 'primary' : 'secondary'}
              aria-pressed={key === group}
              onClick={() => setSearchParams(key === 'active' ? {} : { show: key }, { replace: true })}
            >
              {STATUS_GROUPS[key].label}
            </Button>
          ))}
        </div>

        {applications.errorMessage && (
          <Alert tone="danger" title="Could not load your applications">
            {applications.errorMessage}{' '}
            <Button variant="ghost" size="sm" onClick={applications.reload}>
              Retry
            </Button>
          </Alert>
        )}

        {applications.isLoading && !applications.data ? (
          <div className={tableStyles.loadingRow}>
            <Spinner label="Loading applications" />
          </div>
        ) : applications.data && applications.data.items.length === 0 ? (
          <EmptyState
            icon={<Send />}
            title={group === 'active' ? 'Nothing to do right now' : 'No applications here'}
            description="Open a job from your matches and choose Prepare application."
            action={
              <Link className={styles.emptyLink} to="/app/matches">
                See your matches
              </Link>
            }
          />
        ) : (
          applications.data && (
            <>
              <div className={tableStyles.wrapper}>
                <table className={tableStyles.table}>
                  <thead>
                    <tr>
                      <th scope="col">Job</th>
                      <th scope="col">Status</th>
                      <th scope="col">Match</th>
                      <th scope="col">Last change</th>
                    </tr>
                  </thead>
                  <tbody>
                    {applications.data.items.map((application) => (
                      <tr key={application.id}>
                        <td data-label="Job">
                          <div>
                            <Link className={tableStyles.primaryText} to={`/app/applications/${application.id}`}>
                              {application.job.title}
                            </Link>
                            <div className={tableStyles.secondaryText}>
                              {application.job.company_name}
                              {application.origin === 'AUTOMATION' && ' · prepared by automation'}
                            </div>
                          </div>
                        </td>
                        <td data-label="Status">
                          <Badge tone={STATUS_TONES[application.status]}>{STATUS_LABELS[application.status]}</Badge>
                        </td>
                        <td data-label="Match">{application.match_score ?? '—'}</td>
                        <td data-label="Last change">{formatDate(application.updated_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Pagination
                page={page}
                pageSize={PAGE_SIZE}
                total={applications.data.total}
                onPageChange={(next) => {
                  const params = new URLSearchParams(searchParams)
                  if (next > 1) params.set('page', String(next))
                  else params.delete('page')
                  setSearchParams(params, { replace: true })
                }}
              />
            </>
          )
        )}
      </Card>
    </>
  )
}
