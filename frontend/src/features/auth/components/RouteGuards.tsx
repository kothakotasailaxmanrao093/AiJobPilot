/**
 * Route guards. These only decide what to *show*; the backend enforces every
 * permission independently.
 */
import type { ReactNode } from 'react'
import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { FullPageSpinner } from '../../../components/ui/Spinner'
import { useAuth } from '../context/authContext'
import type { UserRole } from '../types'

export const DEFAULT_SIGNED_IN_PATH = '/app'

/** Renders child routes for signed-in users; sends others to /login. */
export function RequireAuth() {
  const { status } = useAuth()
  const location = useLocation()
  if (status === 'restoring') return <FullPageSpinner label="Loading your workspace" />
  if (status === 'anonymous') {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />
  }
  return <Outlet />
}

/** Renders children only for the given roles; others see the dashboard. */
export function RequireRole({ roles, children }: { roles: UserRole[]; children: ReactNode }) {
  const { user } = useAuth()
  if (!user || !roles.includes(user.role)) return <Navigate to={DEFAULT_SIGNED_IN_PATH} replace />
  return <>{children}</>
}

/** Sign-in/sign-up pages: signed-in users are sent into the app. */
export function GuestOnly() {
  const { status } = useAuth()
  if (status === 'restoring') return <FullPageSpinner label="Loading" />
  if (status === 'authenticated') return <Navigate to={DEFAULT_SIGNED_IN_PATH} replace />
  return <Outlet />
}
