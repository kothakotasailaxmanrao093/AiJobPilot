import { type FormEvent, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Button } from '../../../components/ui/Button'
import { Dialog } from '../../../components/ui/Dialog'
import { Alert, Card, PageHeader } from '../../../components/ui/Feedback'
import { PasswordField, SelectField, TextField } from '../../../components/ui/FormField'
import { ApiError, describeError } from '../../../lib/api/apiError'
import { listTimezones } from '../../../lib/timezones'
import { authApi } from '../../auth/api/authApi'
import { useAuth } from '../../auth/context/authContext'
import { MINIMUM_PASSWORD_LENGTH, findPasswordProblem } from '../../auth/passwordPolicy'
import { accountApi } from '../api/accountApi'
import styles from './AccountSettingsPage.module.css'

export function AccountSettingsPage() {
  return (
    <>
      <PageHeader title="Account settings" description="Your name, timezone, password and data." />
      <div className={styles.grid}>
        <ProfileSettingsCard />
        <ChangePasswordCard />
        <YourDataCard />
      </div>
    </>
  )
}

function ProfileSettingsCard() {
  const { user, setCurrentUser } = useAuth()
  const [fullName, setFullName] = useState(user?.full_name ?? '')
  const [timezone, setTimezone] = useState(user?.timezone ?? 'UTC')
  const [feedback, setFeedback] = useState<{ tone: 'success' | 'danger'; message: string } | null>(null)
  const [isSaving, setIsSaving] = useState(false)
  const timezoneOptions = useMemo(() => listTimezones().map((zone) => ({ value: zone, label: zone })), [])

  if (!user) return null
  const hasChanges = fullName.trim() !== user.full_name || timezone !== user.timezone

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setFeedback(null)
    setIsSaving(true)
    try {
      const updated = await accountApi.updateSettings({ full_name: fullName.trim(), timezone })
      setCurrentUser(updated)
      setFeedback({ tone: 'success', message: 'Saved.' })
    } catch (error) {
      setFeedback({ tone: 'danger', message: describeError(error) })
    } finally {
      setIsSaving(false)
    }
  }

  return (
    <Card title="Profile" description="Your timezone decides when daily automation runs.">
      <form className={styles.form} onSubmit={handleSubmit}>
        {feedback && <Alert tone={feedback.tone}>{feedback.message}</Alert>}
        <TextField label="Email" value={user.email} disabled hint="Contact support to change your email." />
        <TextField
          label="Full name"
          autoComplete="name"
          required
          maxLength={120}
          value={fullName}
          onChange={(event) => setFullName(event.target.value)}
        />
        <SelectField
          label="Timezone"
          value={timezone}
          options={timezoneOptions}
          onChange={(event) => setTimezone(event.target.value)}
        />
        <div className={styles.actions}>
          <Button type="submit" isLoading={isSaving} disabled={!hasChanges || !fullName.trim()}>
            Save changes
          </Button>
        </div>
      </form>
    </Card>
  )
}

function ChangePasswordCard() {
  const { user } = useAuth()
  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [newPasswordError, setNewPasswordError] = useState<string | undefined>()
  const [feedback, setFeedback] = useState<{ tone: 'success' | 'danger'; message: string } | null>(null)
  const [isSaving, setIsSaving] = useState(false)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setFeedback(null)
    const problem = findPasswordProblem(newPassword, user?.email ?? '')
    setNewPasswordError(problem ?? undefined)
    if (problem) return

    setIsSaving(true)
    try {
      await authApi.changePassword(currentPassword, newPassword)
      setCurrentPassword('')
      setNewPassword('')
      setFeedback({ tone: 'success', message: 'Password changed. Other devices have been signed out.' })
    } catch (error) {
      if (error instanceof ApiError) setNewPasswordError(error.messageForField('new_password'))
      setFeedback({ tone: 'danger', message: describeError(error) })
    } finally {
      setIsSaving(false)
    }
  }

  return (
    <Card title="Password" description="Changing it signs you out on every other device.">
      <form className={styles.form} onSubmit={handleSubmit} noValidate>
        {feedback && <Alert tone={feedback.tone}>{feedback.message}</Alert>}
        <PasswordField
          label="Current password"
          autoComplete="current-password"
          value={currentPassword}
          onChange={(event) => setCurrentPassword(event.target.value)}
        />
        <PasswordField
          label="New password"
          autoComplete="new-password"
          hint={`At least ${MINIMUM_PASSWORD_LENGTH} characters.`}
          value={newPassword}
          error={newPasswordError}
          onChange={(event) => setNewPassword(event.target.value)}
        />
        <div className={styles.actions}>
          <Button type="submit" isLoading={isSaving} disabled={!currentPassword || !newPassword}>
            Change password
          </Button>
        </div>
      </form>
    </Card>
  )
}

function YourDataCard() {
  const { logout } = useAuth()
  const navigate = useNavigate()
  const [isExporting, setIsExporting] = useState(false)
  const [exportError, setExportError] = useState<string | null>(null)
  const [isDialogOpen, setIsDialogOpen] = useState(false)
  const [password, setPassword] = useState('')
  const [passwordError, setPasswordError] = useState<string | undefined>()
  const [deleteError, setDeleteError] = useState<string | null>(null)
  const [isDeleting, setIsDeleting] = useState(false)

  async function handleExport() {
    setExportError(null)
    setIsExporting(true)
    try {
      const blob = await accountApi.exportData()
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = `jobpilot-data-${new Date().toISOString().slice(0, 10)}.zip`
      link.click()
      setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch (error) {
      setExportError(describeError(error))
    } finally {
      setIsExporting(false)
    }
  }

  function closeDialog() {
    setIsDialogOpen(false)
    setPassword('')
    setPasswordError(undefined)
    setDeleteError(null)
  }

  async function handleDelete(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setDeleteError(null)
    setIsDeleting(true)
    try {
      await accountApi.deleteAccount(password)
    } catch (error) {
      if (error instanceof ApiError) setPasswordError(error.messageForField('password'))
      setDeleteError(describeError(error))
      setIsDeleting(false)
      return
    }
    // Leave the signed-in area first: signing out while still inside it would
    // send the route guard's redirect to the sign-in page instead.
    navigate('/account-deleted', { replace: true })
    // The account is gone; this only clears the session held in this browser.
    await logout().catch(() => undefined)
  }

  return (
    <Card title="Your data" description="Take a copy of everything, or delete it for good." className={styles.dataCard}>
      <div className={styles.dataRows}>
        <div className={styles.dataRow}>
          <div>
            <p className={styles.dataTitle}>Download your data</p>
            <p className={styles.dataText}>
              A ZIP with your account, profile, preferences, applications, notifications and resume files.
            </p>
          </div>
          <Button variant="secondary" onClick={handleExport} isLoading={isExporting}>
            Download my data
          </Button>
        </div>
        {exportError && <Alert tone="danger">{exportError}</Alert>}
        <div className={styles.dataRow}>
          <div>
            <p className={styles.dataTitle}>Delete your account</p>
            <p className={styles.dataText}>
              Removes your account and everything in it, including resume files. This cannot be undone.
            </p>
          </div>
          <Button variant="danger" onClick={() => setIsDialogOpen(true)}>
            Delete account
          </Button>
        </div>
      </div>

      <Dialog
        isOpen={isDialogOpen}
        title="Delete your account?"
        description="Your profile, resumes, applications and settings are deleted at once. Consider downloading your data first."
        onClose={closeDialog}
      >
        <form className={styles.form} onSubmit={handleDelete} noValidate>
          {deleteError && !passwordError && <Alert tone="danger">{deleteError}</Alert>}
          <PasswordField
            label="Your password"
            autoComplete="current-password"
            value={password}
            error={passwordError}
            onChange={(event) => {
              setPassword(event.target.value)
              setPasswordError(undefined)
            }}
          />
          <div className={styles.actions}>
            <Button variant="secondary" onClick={closeDialog}>
              Keep my account
            </Button>
            <Button type="submit" variant="danger" isLoading={isDeleting} disabled={!password}>
              Delete everything
            </Button>
          </div>
        </form>
      </Dialog>
    </Card>
  )
}
