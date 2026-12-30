import { type FormEvent, useState } from 'react'
import { Link } from 'react-router-dom'
import { AuthLayout } from '../../../components/layout/AuthLayout'
import { Button } from '../../../components/ui/Button'
import { Alert } from '../../../components/ui/Feedback'
import { TextField } from '../../../components/ui/FormField'
import { describeError } from '../../../lib/api/apiError'
import { authApi } from '../api/authApi'
import styles from './AuthForms.module.css'

export function ForgotPasswordPage() {
  const [email, setEmail] = useState('')
  const [confirmation, setConfirmation] = useState<string | null>(null)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setErrorMessage(null)
    setIsSubmitting(true)
    try {
      const response = await authApi.requestPasswordReset(email.trim())
      setConfirmation(response.message)
    } catch (error) {
      setErrorMessage(describeError(error))
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <AuthLayout
      title="Reset your password"
      subtitle="Enter your account email and we will send you a reset link."
      footer={<Link to="/login">Back to sign in</Link>}
    >
      {confirmation ? (
        <Alert tone="success" title="Check your inbox">
          {confirmation} The link expires soon and works once.
        </Alert>
      ) : (
        <form className={styles.form} onSubmit={handleSubmit} noValidate>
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
          <Button type="submit" size="lg" fullWidth isLoading={isSubmitting} disabled={!email}>
            Send reset link
          </Button>
        </form>
      )}
    </AuthLayout>
  )
}
