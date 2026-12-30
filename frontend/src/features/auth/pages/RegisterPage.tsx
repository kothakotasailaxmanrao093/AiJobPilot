/**
 * Sign-up by invitation. JobPilot is invite-only: the admin sends a link to
 * /accept-invite?token=…; this page checks it, shows the invited email
 * (read-only) and creates the account. Without a token it explains how to
 * get an invite instead of showing a form that could never succeed.
 */
import { type FormEvent, useCallback, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { AuthLayout } from '../../../components/layout/AuthLayout'
import { Button } from '../../../components/ui/Button'
import { Alert } from '../../../components/ui/Feedback'
import { PasswordField, TextField } from '../../../components/ui/FormField'
import { Spinner } from '../../../components/ui/Spinner'
import { ApiError, describeError } from '../../../lib/api/apiError'
import { useApiResource } from '../../../lib/hooks/useApiResource'
import { detectTimezone } from '../../../lib/timezones'
import { authApi } from '../api/authApi'
import { DEFAULT_SIGNED_IN_PATH } from '../components/RouteGuards'
import { useAuth } from '../context/authContext'
import { MINIMUM_PASSWORD_LENGTH, findPasswordProblem } from '../passwordPolicy'
import styles from './AuthForms.module.css'

const signInFooter = (
  <>
    Already have an account? <Link to="/login">Sign in</Link>
  </>
)

export function RegisterPage() {
  const [searchParams] = useSearchParams()
  const token = searchParams.get('token') ?? ''

  if (!token) {
    return (
      <AuthLayout title="JobPilot is invite-only" subtitle="Accounts are created from an invitation." footer={signInFooter}>
        <Alert tone="info">
          Ask the JobPilot admin to invite you. You will get a link that opens the sign-up form with your email filled
          in.
        </Alert>
      </AuthLayout>
    )
  }
  return <AcceptInvitation token={token} />
}

function AcceptInvitation({ token }: { token: string }) {
  const loadInvitation = useCallback((signal: AbortSignal) => authApi.lookUpInvitation(token, signal), [token])
  const invitation = useApiResource(loadInvitation)

  if (invitation.errorMessage) {
    return (
      <AuthLayout title="Invitation not valid" subtitle="This link cannot be used to sign up." footer={signInFooter}>
        <Alert tone="warning">{invitation.errorMessage}</Alert>
      </AuthLayout>
    )
  }
  if (!invitation.data) {
    return (
      <AuthLayout title="Checking your invitation" subtitle="One moment.">
        <Spinner label="Checking your invitation" />
      </AuthLayout>
    )
  }
  return <RegisterForm token={token} email={invitation.data.email} />
}

type FieldName = 'full_name' | 'password'
type FieldErrors = Partial<Record<FieldName, string>>

function RegisterForm({ token, email }: { token: string; email: string }) {
  const { register } = useAuth()
  const navigate = useNavigate()
  const [fullName, setFullName] = useState('')
  const [password, setPassword] = useState('')
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({})
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)

  function validate(): FieldErrors {
    const errors: FieldErrors = {}
    if (!fullName.trim()) errors.full_name = 'Enter your name.'
    const passwordProblem = findPasswordProblem(password, email)
    if (passwordProblem) errors.password = passwordProblem
    return errors
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setErrorMessage(null)
    const errors = validate()
    setFieldErrors(errors)
    if (Object.keys(errors).length > 0) return

    setIsSubmitting(true)
    try {
      await register({ invitation_token: token, full_name: fullName.trim(), password, timezone: detectTimezone() })
      navigate(DEFAULT_SIGNED_IN_PATH, { replace: true })
    } catch (error) {
      if (error instanceof ApiError && error.fieldErrors.length > 0) {
        setFieldErrors({
          full_name: error.messageForField('full_name'),
          password: error.messageForField('password'),
        })
      }
      setErrorMessage(describeError(error))
      setIsSubmitting(false)
    }
  }

  return (
    <AuthLayout
      title="Create your account"
      subtitle="Set up your profile once. JobPilot does the repetitive work."
      footer={signInFooter}
    >
      <form className={styles.form} onSubmit={handleSubmit} noValidate>
        {errorMessage && <Alert tone="danger">{errorMessage}</Alert>}
        <TextField label="Email" type="email" value={email} readOnly hint="From your invitation." />
        <TextField
          label="Full name"
          autoComplete="name"
          required
          value={fullName}
          error={fieldErrors.full_name}
          onChange={(event) => setFullName(event.target.value)}
        />
        <PasswordField
          label="Password"
          autoComplete="new-password"
          required
          hint={`At least ${MINIMUM_PASSWORD_LENGTH} characters. A short phrase works well.`}
          value={password}
          error={fieldErrors.password}
          onChange={(event) => setPassword(event.target.value)}
        />
        <Button type="submit" size="lg" fullWidth isLoading={isSubmitting}>
          Create account
        </Button>
      </form>
    </AuthLayout>
  )
}
