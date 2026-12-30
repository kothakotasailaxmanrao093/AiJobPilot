import { Users } from 'lucide-react'
import { type FormEvent, useCallback, useEffect, useState } from 'react'
import { Button } from '../../../components/ui/Button'
import tableStyles from '../../../components/ui/DataTable.module.css'
import { Dialog } from '../../../components/ui/Dialog'
import { Alert, Badge, Card, EmptyState, PageHeader } from '../../../components/ui/Feedback'
import { SelectField, TextField } from '../../../components/ui/FormField'
import { Pagination } from '../../../components/ui/Pagination'
import { Spinner } from '../../../components/ui/Spinner'
import { describeError } from '../../../lib/api/apiError'
import { formatDate, formatDateTime, humanizeConstant } from '../../../lib/formatters'
import { useApiResource } from '../../../lib/hooks/useApiResource'
import { useAuth } from '../../auth/context/authContext'
import type { User, UserRole, UserStatus } from '../../auth/types'
import { adminApi } from '../api/adminApi'

const PAGE_SIZE = 20
const SEARCH_DEBOUNCE_MS = 300

export function AdminUsersPage() {
  const { user: currentAdmin } = useAuth()
  const [searchInput, setSearchInput] = useState('')
  const [search, setSearch] = useState('')
  const [role, setRole] = useState<UserRole | ''>('')
  const [status, setStatus] = useState<UserStatus | ''>('')
  const [page, setPage] = useState(1)
  const [userToSuspend, setUserToSuspend] = useState<User | null>(null)
  const [actionMessage, setActionMessage] = useState<{ tone: 'success' | 'danger'; text: string } | null>(null)
  const [busyUserId, setBusyUserId] = useState<string | null>(null)

  // Debounce typing so we query once the admin pauses.
  useEffect(() => {
    const timer = setTimeout(() => {
      setSearch(searchInput.trim())
      setPage(1)
    }, SEARCH_DEBOUNCE_MS)
    return () => clearTimeout(timer)
  }, [searchInput])

  const loadUsers = useCallback(
    (signal: AbortSignal) => adminApi.listUsers({ page, pageSize: PAGE_SIZE, search, role, status }, signal),
    [page, search, role, status],
  )
  const users = useApiResource(loadUsers)

  async function reactivate(target: User) {
    setBusyUserId(target.id)
    setActionMessage(null)
    try {
      await adminApi.reactivateUser(target.id)
      setActionMessage({ tone: 'success', text: `${target.email} was reactivated.` })
      users.reload()
    } catch (error) {
      setActionMessage({ tone: 'danger', text: describeError(error) })
    } finally {
      setBusyUserId(null)
    }
  }

  return (
    <>
      <PageHeader title="Users" description="Everyone with a JobPilot account." />
      <Card>
        <div className={tableStyles.toolbar}>
          <TextField
            label="Search by email"
            type="search"
            placeholder="name@company.com"
            value={searchInput}
            onChange={(event) => setSearchInput(event.target.value)}
          />
          <SelectField
            label="Role"
            value={role}
            onChange={(event) => {
              setRole(event.target.value as UserRole | '')
              setPage(1)
            }}
            options={[
              { value: '', label: 'All roles' },
              { value: 'USER', label: 'User' },
              { value: 'SUPER_ADMIN', label: 'Super admin' },
            ]}
          />
          <SelectField
            label="Status"
            value={status}
            onChange={(event) => {
              setStatus(event.target.value as UserStatus | '')
              setPage(1)
            }}
            options={[
              { value: '', label: 'All statuses' },
              { value: 'ACTIVE', label: 'Active' },
              { value: 'SUSPENDED', label: 'Suspended' },
            ]}
          />
        </div>

        {actionMessage && <Alert tone={actionMessage.tone}>{actionMessage.text}</Alert>}
        {users.errorMessage && (
          <Alert tone="danger" title="Could not load users">
            {users.errorMessage}{' '}
            <Button variant="ghost" size="sm" onClick={users.reload}>
              Retry
            </Button>
          </Alert>
        )}

        {users.isLoading && !users.data ? (
          <div className={tableStyles.loadingRow}>
            <Spinner label="Loading users" />
          </div>
        ) : users.data && users.data.items.length === 0 ? (
          <EmptyState
            icon={<Users />}
            title="No users found"
            description="Nobody matches these filters. Try a different search."
          />
        ) : (
          users.data && (
            <>
              <div className={tableStyles.wrapper}>
                <table className={tableStyles.table}>
                  <thead>
                    <tr>
                      <th scope="col">User</th>
                      <th scope="col">Role</th>
                      <th scope="col">Status</th>
                      <th scope="col">Joined</th>
                      <th scope="col">Last sign-in</th>
                      <th scope="col">
                        <span className="visually-hidden">Actions</span>
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {users.data.items.map((listedUser) => (
                      <tr key={listedUser.id}>
                        <td data-label="User">
                          <div>
                            <div className={tableStyles.primaryText}>{listedUser.full_name}</div>
                            <div className={tableStyles.secondaryText}>{listedUser.email}</div>
                          </div>
                        </td>
                        <td data-label="Role">
                          <Badge tone={listedUser.role === 'SUPER_ADMIN' ? 'info' : 'neutral'}>
                            {humanizeConstant(listedUser.role)}
                          </Badge>
                        </td>
                        <td data-label="Status">
                          <Badge tone={listedUser.status === 'ACTIVE' ? 'success' : 'danger'}>
                            {humanizeConstant(listedUser.status)}
                          </Badge>
                        </td>
                        <td data-label="Joined">{formatDate(listedUser.created_at)}</td>
                        <td data-label="Last sign-in">{formatDateTime(listedUser.last_login_at)}</td>
                        <td className={tableStyles.actionsCell}>
                          {listedUser.id === currentAdmin?.id ? (
                            <span className={tableStyles.secondaryText}>You</span>
                          ) : listedUser.status === 'ACTIVE' ? (
                            <Button variant="secondary" size="sm" onClick={() => setUserToSuspend(listedUser)}>
                              Suspend
                            </Button>
                          ) : (
                            <Button
                              variant="secondary"
                              size="sm"
                              isLoading={busyUserId === listedUser.id}
                              onClick={() => reactivate(listedUser)}
                            >
                              Reactivate
                            </Button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Pagination page={page} pageSize={PAGE_SIZE} total={users.data.total} onPageChange={setPage} />
            </>
          )
        )}
      </Card>

      <SuspendUserDialog
        key={userToSuspend?.id ?? 'closed'}
        user={userToSuspend}
        onClose={() => setUserToSuspend(null)}
        onSuspended={(suspended) => {
          setUserToSuspend(null)
          setActionMessage({ tone: 'success', text: `${suspended.email} was suspended and signed out.` })
          users.reload()
        }}
      />
    </>
  )
}

interface SuspendUserDialogProps {
  user: User | null
  onClose: () => void
  onSuspended: (user: User) => void
}

function SuspendUserDialog({ user, onClose, onSuspended }: SuspendUserDialogProps) {
  const [reason, setReason] = useState('')
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!user) return
    setIsSubmitting(true)
    setErrorMessage(null)
    try {
      onSuspended(await adminApi.suspendUser(user.id, reason.trim()))
    } catch (error) {
      setErrorMessage(describeError(error))
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <Dialog
      isOpen={user !== null}
      onClose={onClose}
      title="Suspend user"
      description={user ? `${user.email} will be signed out everywhere and cannot sign in.` : undefined}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="danger" type="submit" form="suspend-user-form" isLoading={isSubmitting} disabled={reason.trim().length < 3}>
            Suspend user
          </Button>
        </>
      }
    >
      <form id="suspend-user-form" onSubmit={handleSubmit}>
        {errorMessage && <Alert tone="danger">{errorMessage}</Alert>}
        <TextField
          label="Reason"
          hint="Recorded in the audit log."
          required
          maxLength={500}
          value={reason}
          onChange={(event) => setReason(event.target.value)}
        />
      </form>
    </Dialog>
  )
}
