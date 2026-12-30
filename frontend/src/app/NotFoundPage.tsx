import { Compass } from 'lucide-react'
import { Link } from 'react-router-dom'
import { EmptyState } from '../components/ui/Feedback'

export function NotFoundPage() {
  return (
    <main id="main-content" style={{ paddingTop: 'var(--space-16)' }}>
      <EmptyState
        icon={<Compass />}
        title="Page not found"
        description="The page you are looking for does not exist or has moved."
        action={<Link to="/">Go to the home page</Link>}
      />
    </main>
  )
}
