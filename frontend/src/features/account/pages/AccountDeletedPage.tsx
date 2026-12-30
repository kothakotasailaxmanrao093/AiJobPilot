/**
 * Shown once, right after an account is deleted. A public route (no guards),
 * so signing out underneath it does not redirect anywhere.
 */
import { Link } from 'react-router-dom'
import { AuthLayout } from '../../../components/layout/AuthLayout'
import { Alert } from '../../../components/ui/Feedback'

export function AccountDeletedPage() {
  return (
    <AuthLayout
      title="Account deleted"
      subtitle="Thank you for trying JobPilot."
      footer={<Link to="/">Back to the home page</Link>}
    >
      <Alert tone="success">Your account and all of its data have been deleted.</Alert>
    </AuthLayout>
  )
}
