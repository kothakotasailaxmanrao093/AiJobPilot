/** Top-bar link to notifications with the unread count. Refreshes on navigation and every minute. */
import { Bell } from 'lucide-react'
import { useCallback, useEffect } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { useApiResource } from '../../../lib/hooks/useApiResource'
import { notificationsApi } from '../api/notificationsApi'
import styles from './NotificationBell.module.css'

const REFRESH_MS = 60_000

export function NotificationBell() {
  const { pathname } = useLocation()
  // Re-created per page so the count refreshes whenever the user navigates.
  const loadCount = useCallback(
    (signal: AbortSignal) => notificationsApi.unreadCount(signal),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [pathname],
  )
  const count = useApiResource(loadCount)
  const { reload } = count
  useEffect(() => {
    const timer = setInterval(reload, REFRESH_MS)
    return () => clearInterval(timer)
  }, [reload])

  const unread = count.data?.unread ?? 0
  return (
    <Link
      to="/app/notifications"
      className={styles.bell}
      aria-label={unread ? `Notifications, ${unread} unread` : 'Notifications'}
    >
      <Bell aria-hidden="true" />
      {unread > 0 && (
        <span className={styles.count} aria-hidden="true">
          {unread > 9 ? '9+' : unread}
        </span>
      )}
    </Link>
  )
}
