/**
 * Is the platform healthy? Job board health and the daily tasks' recent runs,
 * so a missed schedule or a failing board is noticed without reading logs.
 */
import { useCallback, useState } from 'react'
import tableStyles from '../../../components/ui/DataTable.module.css'
import { Alert, Badge, Card, PageHeader } from '../../../components/ui/Feedback'
import { Pagination } from '../../../components/ui/Pagination'
import { Spinner } from '../../../components/ui/Spinner'
import { formatDateTime } from '../../../lib/formatters'
import { useApiResource } from '../../../lib/hooks/useApiResource'
import { type AutomationRun, type RunStatus, type RunType, systemApi } from '../api/systemApi'
import styles from './AdminSystemPage.module.css'

const PAGE_SIZE = 20
// A daily task that has not run for longer than this is worth a look.
const STALE_AFTER_HOURS = 36

const RUN_LABELS: Record<RunType, string> = {
  JOB_SYNC: 'Job board sync',
  MATCH_REFRESH: 'Match refresh',
  AUTO_PREPARE: 'Automatic drafts',
  FOLLOW_UPS: 'Follow-up reminders',
}

const STATUS_TONES: Record<RunStatus, 'success' | 'danger' | 'info'> = {
  SUCCEEDED: 'success',
  FAILED: 'danger',
  RUNNING: 'info',
}

const STATUS_LABELS: Record<RunStatus, string> = { SUCCEEDED: 'Succeeded', FAILED: 'Failed', RUNNING: 'Running' }

function hoursSince(iso: string): number {
  return (Date.now() - new Date(iso).getTime()) / 3_600_000
}

export function AdminSystemPage() {
  const [page, setPage] = useState(1)
  const loadStatus = useCallback((signal: AbortSignal) => systemApi.getStatus(signal), [])
  const status = useApiResource(loadStatus)
  const loadRuns = useCallback((signal: AbortSignal) => systemApi.listRuns({ page, pageSize: PAGE_SIZE }, signal), [page])
  const runs = useApiResource(loadRuns)
  const data = status.data
  const lastSync = data?.latest_runs.find((run) => run.run_type === 'JOB_SYNC')

  return (
    <>
      <PageHeader title="System status" description="Job boards and the daily scheduled tasks." />
      {status.errorMessage && <Alert tone="danger">{status.errorMessage}</Alert>}
      {data && (
        <>
          {!data.cron_configured && (
            <Alert tone="warning" title="The daily schedule is not set up">
              Set CRON_SECRET on the API and the two GitHub secrets described in docs/DEPLOYMENT.md. Until then, jobs
              only sync when you press Sync, and no automatic drafts or reminders are made.
            </Alert>
          )}
          {data.cron_configured && (!lastSync || hoursSince(lastSync.started_at) > STALE_AFTER_HOURS) && (
            <Alert tone="warning" title="The daily tasks have not run recently">
              Check the "Scheduled tasks" workflow in GitHub Actions.
            </Alert>
          )}
          <ul className={styles.tiles}>
            <li className={styles.tile}>
              <span className={styles.tileLabel}>Open jobs listed</span>
              <strong className={styles.tileValue}>{data.listed_jobs.toLocaleString()}</strong>
              <span>
                {data.last_job_sync_at ? `Last synced ${formatDateTime(data.last_job_sync_at)}` : 'Never synced'}
              </span>
            </li>
            <li className={styles.tile}>
              <span className={styles.tileLabel}>Healthy job boards</span>
              <strong className={styles.tileValue}>{data.job_sources_by_health.HEALTHY ?? 0}</strong>
              <span>
                {data.job_sources_by_health.FAILING ?? 0} failing, {data.job_sources_by_health.NEVER_SYNCED ?? 0} never
                synced, {data.job_sources_by_health.DISABLED ?? 0} turned off
              </span>
            </li>
            <li className={styles.tile}>
              <span className={styles.tileLabel}>Failed runs, last 7 days</span>
              <strong className={styles.tileValue}>{data.failed_runs_last_7_days}</strong>
              <span>{data.cron_configured ? 'Schedule configured' : 'Schedule not configured'}</span>
            </li>
          </ul>
        </>
      )}

      <Card title="Recent runs" description="Each task runs at most once a day (per user for matches and drafts).">
        {runs.errorMessage && <Alert tone="danger">{runs.errorMessage}</Alert>}
        {runs.isLoading && !runs.data ? (
          <div className={tableStyles.loadingRow}>
            <Spinner label="Loading runs" />
          </div>
        ) : runs.data && runs.data.items.length === 0 ? (
          <p className={styles.muted}>No runs yet.</p>
        ) : (
          runs.data && (
            <>
              <div className={tableStyles.wrapper}>
                <table className={tableStyles.table}>
                  <thead>
                    <tr>
                      <th scope="col">Task</th>
                      <th scope="col">Status</th>
                      <th scope="col">Started</th>
                      <th scope="col">Result</th>
                    </tr>
                  </thead>
                  <tbody>
                    {runs.data.items.map((run: AutomationRun) => (
                      <tr key={run.id}>
                        <td data-label="Task">
                          <div>
                            <div className={tableStyles.primaryText}>{RUN_LABELS[run.run_type]}</div>
                            <div className={tableStyles.secondaryText}>
                              {run.user_id ? (run.user_email ?? 'Deleted user') : 'Platform'} · {run.local_date}
                            </div>
                          </div>
                        </td>
                        <td data-label="Status">
                          <Badge tone={STATUS_TONES[run.status]}>{STATUS_LABELS[run.status]}</Badge>
                        </td>
                        <td data-label="Started">{formatDateTime(run.started_at)}</td>
                        <td data-label="Result">
                          <span className={tableStyles.secondaryText}>{run.detail || '—'}</span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Pagination page={page} pageSize={PAGE_SIZE} total={runs.data.total} onPageChange={setPage} />
            </>
          )
        )}
      </Card>
    </>
  )
}
