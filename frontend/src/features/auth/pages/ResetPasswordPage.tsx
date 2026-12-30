import { type FormEvent, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { AuthLayout } from '../../../components/layout/AuthLayout'
import { Button } from '../../../components/ui/Button'
import { Alert } from '../../../components/ui/Feedback'
import { PasswordField } from '../../../components/ui/FormField'
import { ApiError, describeError } from '../../../lib/api/apiError'
import { authApi } from '../api/authApi'
import { MINIMUM_PASSWORD_LENGTH, findPasswordProblem } from '../passwordPolicy'
import styles from './AuthForms.module.css'

export function ResetPasswordPage() {
  const [searchParams] = useSearchParams()
  const navigate = useNavigate()
  const token = searchParams.get('token') ?? ''
  const [password, setPassword] = useState('')
  const [passwordError, setPasswordError] = useState<string | undefined>()
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setErrorMessage(null)
    const problem = findPasswordProblem(password, '')
    setPasswordError(problem ?? undefined)
    if (problem) return

    setIsSubmitting(true)
    try {
      const response = await authApi.resetPassword(token, password)
      navigate('/login', { replace: true, state: { notice: response.message } })
    } catch (error) {
      if (error instanceof ApiError) setPasswordError(error.messageForField('new_password'))
      setErrorMessage(describeError(error))
      setIsSubmitting(false)
    }
  }

  if (!token) {
    return (
      <AuthLayout title="Link incomplete" subtitle="This reset link is missing its code.">
        <Alert tone="warning">
          Open the link from your email again, or <Link to="/forgot-password">request a new one</Link>.
        </Alert>
      </AuthLayout>
    )
  }

  return (
    <AuthLayout
      title="Choose a new password"
      subtitle="You will be signed out everywhere else."
      footer={<Link to="/login">Back to sign in</Link>}
    >
      <form className={styles.form} onSubmit={handleSubmit} noValidate>
        {errorMessage && <Alert tone="danger">{errorMessage}</Alert>}
        <PasswordField
          label="New password"
          autoComplete="new-password"
          required
          hint={`At least ${MINIMUM_PASSWORD_LENGTH} characters.`}
          value={password}
          error={passwordError}
          onChange={(event) => setPassword(event.target.value)}
        />
        <Button type="submit" size="lg" fullWidth isLoading={isSubmitting}>
          Set new password
        </Button>
      </form>
    </AuthLayout>
  )
}
