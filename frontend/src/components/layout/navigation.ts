/**
 * Sidebar navigation. Only screens that are actually built appear here, so
 * there are never dead links. New features add their entry when they ship.
 */
import {
  Activity,
  Bot,
  Briefcase,
  FileText,
  LayoutDashboard,
  ListChecks,
  type LucideIcon,
  MailPlus,
  Rss,
  ScrollText,
  Send,
  Settings,
  SlidersHorizontal,
  Target,
  UserRound,
  Users,
} from 'lucide-react'
import type { UserRole } from '../../features/auth/types'

export interface NavigationItem {
  label: string
  path: string
  icon: LucideIcon
  /** Roles that see this item; omitted means everyone signed in. */
  roles?: UserRole[]
}

export interface NavigationSection {
  title?: string
  items: NavigationItem[]
}

export const NAVIGATION: NavigationSection[] = [
  {
    items: [
      { label: 'Dashboard', path: '/app', icon: LayoutDashboard },
      { label: 'Matches', path: '/app/matches', icon: Target },
      { label: 'Apply queue', path: '/app/apply', icon: ListChecks },
      { label: 'Applications', path: '/app/applications', icon: Send },
      { label: 'Jobs', path: '/app/jobs', icon: Briefcase },
      { label: 'Profile', path: '/app/profile', icon: UserRound },
      { label: 'Resumes', path: '/app/resumes', icon: FileText },
      { label: 'Job preferences', path: '/app/preferences', icon: SlidersHorizontal },
      { label: 'Automation', path: '/app/automation', icon: Bot },
      { label: 'Account settings', path: '/app/account', icon: Settings },
    ],
  },
  {
    title: 'Administration',
    items: [
      { label: 'Users', path: '/app/admin/users', icon: Users, roles: ['SUPER_ADMIN'] },
      { label: 'Invitations', path: '/app/admin/invitations', icon: MailPlus, roles: ['SUPER_ADMIN'] },
      { label: 'Job sources', path: '/app/admin/job-sources', icon: Rss, roles: ['SUPER_ADMIN'] },
      { label: 'Audit log', path: '/app/admin/audit-logs', icon: ScrollText, roles: ['SUPER_ADMIN'] },
      { label: 'System status', path: '/app/admin/system', icon: Activity, roles: ['SUPER_ADMIN'] },
    ],
  },
]

/** Sections and items visible to `role`; empty sections are dropped. */
export function navigationForRole(role: UserRole): NavigationSection[] {
  return NAVIGATION.map((section) => ({
    ...section,
    items: section.items.filter((item) => !item.roles || item.roles.includes(role)),
  })).filter((section) => section.items.length > 0)
}
