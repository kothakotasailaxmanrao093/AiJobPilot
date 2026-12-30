import { ScrollText } from 'lucide-react'
import { useCallback, useState } from 'react'
import { Button } from '../../../components/ui/Button'
import tableStyles from '../../../components/ui/DataTable.module.css'
import { Alert, Badge, Card, EmptyState, PageHeader, type Tone } from '../../../components/ui/Feedback'
import { SelectField } from '../../../components/ui/FormField'
import { Pagination } from '../../../components/ui/Pagination'
import { Spinner } from '../../../components/ui/Spinner'
import { formatDateTime, humanizeConstant } from '../../../lib/formatters'
import { useApiResource } from '../../../lib/hooks/useApiResource'
import { AUDIT_ACTIONS, adminApi } from '../api/adminApi'

const PAGE_SIZE = 25

const ACTION_TONES: Record<string, Tone> = {
  LOGIN_FAILED: 'warning',
  REFRESH_TOKEN_REUSE_DETECTED: 'danger',
  USER_SUSPENDED: 'danger',
  USER_REACTIVATED: 'success',
  SUPER_ADMIN_CREATED: 'info',
}

export function AdminAuditLogPage() {
  const [action, setAction] = useState('')
  const [page, setPage] = useState(1)
  const loadEntries = useCallback(
    (signal: AbortSignal) => adminApi.listAuditLogs({ page, pageSize: PAGE_SIZE, action }, signal),
    [page, action],
  )
  const entries = useApiResource(loadEntries)

  return (
    <>
      <PageHeader title="Audit log" description="Security and administrative events, newest first." />
      <Card>
        <div className={tableStyles.toolbar}>
          <SelectField
            label="Event"
            value={action}
            onChange={(event) => {
              setAction(event.target.value)
              setPage(1)
            }}
            options={[
              { value: '', label: 'All events' },
              ...AUDIT_ACTIONS.map((value) => ({ value, label: humanizeConstant(value) })),
            ]}
          />
        </div>

        {entries.errorMessage && (
          <Alert tone="danger" title="Could not load the audit log">
            {entries.errorMessage}{' '}
            <Button variant="ghost" size="sm" onClick={entries.reload}>
              Retry
            </Button>
          </Alert>
        )}

        {entries.isLoading && !entries.data ? (
          <div className={tableStyles.loadingRow}>
            <Spinner label="Loading audit log" />
          </div>
        ) : entries.data && entries.data.items.length === 0 ? (
          <EmptyState icon={<ScrollText />} title="No events yet" description="Events appear here as they happen." />
        ) : (
          entries.data && (
            <>
              <div className={tableStyles.wrapper}>
                <table className={tableStyles.table}>
                  <thead>
                    <tr>
                      <th scope="col">When</th>
                      <th scope="col">Event</th>
                      <th scope="col">Actor</th>
                      <th scope="col">Target</th>
                      <th scope="col">Details</th>
                    </tr>
                  </thead>
                  <tbody>
                    {entries.data.items.map((entry) => (
                      <tr key={entry.id}>
                        <td data-label="When">{formatDateTime(entry.created_at)}</td>
                        <td data-label="Event">
                          <Badge tone={ACTION_TONES[entry.action] ?? 'neutral'}>{humanizeConstant(entry.action)}</Badge>
                        </td>
                        <td data-label="Actor">
                          <span className={tableStyles.secondaryText}>{entry.actor_id ?? 'System / anonymous'}</span>
                        </td>
                        <td data-label="Target">
                          <span className={tableStyles.secondaryText}>{entry.target_id ?? '—'}</span>
                        </td>
                        <td data-label="Details">
                          <span className={tableStyles.secondaryText}>{describeMetadata(entry.metadata)}</span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Pagination page={page} pageSize={PAGE_SIZE} total={entries.data.total} onPageChange={setPage} />
            </>
          )
        )}
      </Card>
    </>
  )
}

function describeMetadata(metadata: Record<string, unknown>): string {
  const pairs = Object.entries(metadata)
  if (pairs.length === 0) return '—'
  return pairs.map(([key, value]) => `${humanizeConstant(key)}: ${String(value)}`).join(' · ')
}
