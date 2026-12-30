import { type FormEvent, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { AuthLayout } from '../../../components/layout/AuthLayout'
import { Button } from '../../../components/ui/Button'
import { Alert } from '../../../components/ui/Feedback'
import { PasswordField, TextField } from '../../../components/ui/FormField'
import { describeError } from '../../../lib/api/apiError'
import { DEFAULT_SIGNED_IN_PATH } from '../components/RouteGuards'
import { useAuth } from '../context/authContext'
import styles from './AuthForms.module.css'

interface LocationState {
  from?: string
  notice?: string
}

export function LoginPage() {
  const { login } = useAuth()
  const navigate = useNavigate()
  const locationState = (useLocation().state ?? {}) as LocationState
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setErrorMessage(null)
    setIsSubmitting(true)
    try {
      await login({ email: email.trim(), password })
      navigate(locationState.from ?? DEFAULT_SIGNED_IN_PATH, { replace: true })
    } catch (error) {
      setErrorMessage(describeError(error))
      setIsSubmitting(false)
    }
  }

  return (
    <AuthLayout
      title="Welcome back"
      subtitle="Sign in to see your matches and applications."
      footer={
        <>
          New to JobPilot? <Link to="/register">It is invite-only</Link>
        </>
      }
    >
      <form className={styles.form} onSubmit={handleSubmit} noValidate>
        {locationState.notice && <Alert tone="success">{locationState.notice}</Alert>}
        {errorMessage && <Alert tone="danger">{errorMessage}</Alert>}
        <TextField
          label="Email"
          type="email"
          autoComplete="email"
          inputMode="email"
          required
          value={email}
          onChange={(event) => setEmail(event.target.value)}
        />
        <PasswordField
          label="Password"
          autoComplete="current-password"
          required
          value={password}
          onChange={(event) => setPassword(event.target.value)}
        />
        <Link to="/forgot-password" className={styles.inlineLink}>
          Forgot password?
        </Link>
        <Button type="submit" size="lg" fullWidth isLoading={isSubmitting} disabled={!email || !password}>
          Sign in
        </Button>
      </form>
    </AuthLayout>
  )
}
