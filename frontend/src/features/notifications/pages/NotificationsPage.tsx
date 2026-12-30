/** All notifications, newest first. Opening one marks it read. */
import { Bell } from 'lucide-react'
import { useCallback, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Button } from '../../../components/ui/Button'
import tableStyles from '../../../components/ui/DataTable.module.css'
import { Alert, Card, EmptyState, PageHeader } from '../../../components/ui/Feedback'
import { Pagination } from '../../../components/ui/Pagination'
import { Spinner } from '../../../components/ui/Spinner'
import { describeError } from '../../../lib/api/apiError'
import { formatDateTime } from '../../../lib/formatters'
import { useApiResource } from '../../../lib/hooks/useApiResource'
import { type AppNotification, notificationsApi } from '../api/notificationsApi'
import styles from './NotificationsPage.module.css'

const PAGE_SIZE = 20

export function NotificationsPage() {
  const navigate = useNavigate()
  const [page, setPage] = useState(1)
  const [error, setError] = useState<string | null>(null)
  const load = useCallback((signal: AbortSignal) => notificationsApi.list({ page, pageSize: PAGE_SIZE }, signal), [page])
  const notifications = useApiResource(load)
  const hasUnread = notifications.data?.items.some((item) => !item.read_at) ?? false

  async function open(item: AppNotification) {
    setError(null)
    try {
      if (!item.read_at) await notificationsApi.markRead(item.id)
      if (item.link) navigate(item.link)
      else notifications.reload()
    } catch (caught) {
      setError(describeError(caught))
    }
  }

  async function markAll() {
    setError(null)
    try {
      await notificationsApi.markAllRead()
      notifications.reload()
    } catch (caught) {
      setError(describeError(caught))
    }
  }

  return (
    <>
      <PageHeader
        title="Notifications"
        actions={
          hasUnread ? (
            <Button variant="secondary" onClick={markAll}>
              Mark all as read
            </Button>
          ) : undefined
        }
      />
      <Card>
        {error && <Alert tone="danger">{error}</Alert>}
        {notifications.errorMessage && <Alert tone="danger">{notifications.errorMessage}</Alert>}
        {notifications.isLoading && !notifications.data ? (
          <div className={tableStyles.loadingRow}>
            <Spinner label="Loading notifications" />
          </div>
        ) : notifications.data && notifications.data.items.length === 0 ? (
          <EmptyState
            icon={<Bell />}
            title="No notifications"
            description="You will hear here about new strong matches, applications prepared for you, and follow-up reminders."
          />
        ) : (
          notifications.data && (
            <>
              <ul className={styles.list}>
                {notifications.data.items.map((item) => (
                  <li key={item.id}>
                    <button type="button" className={`${styles.item} ${item.read_at ? '' : styles.unread}`} onClick={() => open(item)}>
                      <span className={styles.title}>
                        {!item.read_at && <span className="visually-hidden">Unread: </span>}
                        {item.title}
                      </span>
                      <span className={styles.body}>{item.body}</span>
                      <time className={styles.time} dateTime={item.created_at}>
                        {formatDateTime(item.created_at)}
                      </time>
                    </button>
                  </li>
                ))}
              </ul>
              <Pagination page={page} pageSize={PAGE_SIZE} total={notifications.data.total} onPageChange={setPage} />
            </>
          )
        )}
      </Card>
    </>
  )
}
