/** Every route in the app, in one place. */
import { Route, Routes } from 'react-router-dom'
import { AppShell } from '../components/layout/AppShell'
import { AccountSettingsPage } from '../features/account/pages/AccountSettingsPage'
import { ApplicationDetailPage } from '../features/applications/pages/ApplicationDetailPage'
import { ApplicationsPage } from '../features/applications/pages/ApplicationsPage'
import { ApplyQueuePage } from '../features/applications/pages/ApplyQueuePage'
import { AdminAuditLogPage } from '../features/admin/pages/AdminAuditLogPage'
import { AdminInvitationsPage } from '../features/admin/pages/AdminInvitationsPage'
import { AdminJobSourcesPage } from '../features/admin/pages/AdminJobSourcesPage'
import { AdminSystemPage } from '../features/admin/pages/AdminSystemPage'
import { AdminUsersPage } from '../features/admin/pages/AdminUsersPage'
import { AccountDeletedPage } from '../features/account/pages/AccountDeletedPage'
import { AutomationPage } from '../features/automation/pages/AutomationPage'
import { GuestOnly, RequireAuth, RequireRole } from '../features/auth/components/RouteGuards'
import { ForgotPasswordPage } from '../features/auth/pages/ForgotPasswordPage'
import { LoginPage } from '../features/auth/pages/LoginPage'
import { RegisterPage } from '../features/auth/pages/RegisterPage'
import { ResetPasswordPage } from '../features/auth/pages/ResetPasswordPage'
import { DashboardPage } from '../features/dashboard/pages/DashboardPage'
import { JobDetailPage } from '../features/jobs/pages/JobDetailPage'
import { JobsPage } from '../features/jobs/pages/JobsPage'
import { MatchesPage } from '../features/matches/pages/MatchesPage'
import { PreferencesPage } from '../features/preferences/pages/PreferencesPage'
import { NotificationsPage } from '../features/notifications/pages/NotificationsPage'
import { ProfilePage } from '../features/profile/pages/ProfilePage'
import { ResumesPage } from '../features/resumes/pages/ResumesPage'
import { LandingPage } from '../features/landing/pages/LandingPage'
import { NotFoundPage } from './NotFoundPage'

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={<LandingPage />} />
      <Route path="/reset-password" element={<ResetPasswordPage />} />

      <Route element={<GuestOnly />}>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
        <Route path="/accept-invite" element={<RegisterPage />} />
        <Route path="/forgot-password" element={<ForgotPasswordPage />} />
      </Route>

      <Route element={<RequireAuth />}>
        <Route path="/app" element={<AppShell />}>
          <Route index element={<DashboardPage />} />
          <Route path="matches" element={<MatchesPage />} />
          <Route path="apply" element={<ApplyQueuePage />} />
          <Route path="applications" element={<ApplicationsPage />} />
          <Route path="applications/:applicationId" element={<ApplicationDetailPage />} />
          <Route path="notifications" element={<NotificationsPage />} />
          <Route path="jobs" element={<JobsPage />} />
          <Route path="jobs/:jobId" element={<JobDetailPage />} />
          <Route path="profile" element={<ProfilePage />} />
          <Route path="resumes" element={<ResumesPage />} />
          <Route path="preferences" element={<PreferencesPage />} />
          <Route path="automation" element={<AutomationPage />} />
          <Route path="account" element={<AccountSettingsPage />} />
          <Route
            path="admin/users"
            element={
              <RequireRole roles={['SUPER_ADMIN']}>
                <AdminUsersPage />
              </RequireRole>
            }
          />
          <Route
            path="admin/invitations"
            element={
              <RequireRole roles={['SUPER_ADMIN']}>
                <AdminInvitationsPage />
              </RequireRole>
            }
          />
          <Route
            path="admin/job-sources"
            element={
              <RequireRole roles={['SUPER_ADMIN']}>
                <AdminJobSourcesPage />
              </RequireRole>
            }
          />
          <Route
            path="admin/audit-logs"
            element={
              <RequireRole roles={['SUPER_ADMIN']}>
                <AdminAuditLogPage />
              </RequireRole>
            }
          />
          <Route
            path="admin/system"
            element={
              <RequireRole roles={['SUPER_ADMIN']}>
                <AdminSystemPage />
              </RequireRole>
            }
          />
        </Route>
      </Route>

      <Route path="/account-deleted" element={<AccountDeletedPage />} />
      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  )
}
