/**
 * Signed-in application frame.
 * - lg and up: permanent sidebar + top bar.
 * - Below lg: top bar with a menu button that opens the sidebar as a drawer.
 */
import { LogOut, Menu, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useAuth } from '../../features/auth/context/authContext'
import { NotificationBell } from '../../features/notifications/components/NotificationBell'
import { humanizeConstant } from '../../lib/formatters'
import { BrandMark } from './BrandMark'
import { navigationForRole } from './navigation'
import styles from './AppShell.module.css'

export function AppShell() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const [isDrawerOpen, setIsDrawerOpen] = useState(false)

  useEffect(() => {
    if (!isDrawerOpen) return
    const closeOnEscape = (event: KeyboardEvent) => event.key === 'Escape' && setIsDrawerOpen(false)
    document.addEventListener('keydown', closeOnEscape)
    return () => document.removeEventListener('keydown', closeOnEscape)
  }, [isDrawerOpen])

  if (!user) return null

  async function handleSignOut() {
    await logout()
    navigate('/login', { replace: true })
  }

  const initials = user.full_name
    .split(/\s+/)
    .map((part) => part[0])
    .join('')
    .slice(0, 2)
    .toUpperCase()

  return (
    <div className={styles.shell}>
      <a href="#main-content" className="skip-link">
        Skip to content
      </a>

      <aside
        id="app-sidebar"
        className={`${styles.sidebar} ${isDrawerOpen ? styles.sidebarOpen : ''}`}
        aria-label="Main navigation"
      >
        <div className={styles.sidebarHeader}>
          <BrandMark to="/app" inverted />
          <button
            type="button"
            className={styles.drawerClose}
            onClick={() => setIsDrawerOpen(false)}
            aria-label="Close navigation"
          >
            <X aria-hidden="true" />
          </button>
        </div>
        <nav className={styles.navigation}>
          {navigationForRole(user.role).map((section, index) => (
            <div key={section.title ?? index} className={styles.navigationSection}>
              {section.title && <p className={styles.sectionTitle}>{section.title}</p>}
              {section.items.map((item) => (
                <NavLink
                  key={item.path}
                  to={item.path}
                  end={item.path === '/app'}
                  onClick={() => setIsDrawerOpen(false)}
                  className={({ isActive }) => `${styles.navLink} ${isActive ? styles.navLinkActive : ''}`}
                >
                  <item.icon aria-hidden="true" />
                  {item.label}
                </NavLink>
              ))}
            </div>
          ))}
        </nav>
        <button type="button" className={styles.signOut} onClick={handleSignOut}>
          <LogOut aria-hidden="true" />
          Sign out
        </button>
      </aside>

      {isDrawerOpen && <div className={styles.scrim} onClick={() => setIsDrawerOpen(false)} aria-hidden="true" />}

      <div className={styles.main}>
        <header className={styles.topbar}>
          <button
            type="button"
            className={styles.menuButton}
            onClick={() => setIsDrawerOpen(true)}
            aria-label="Open navigation"
            aria-expanded={isDrawerOpen}
            aria-controls="app-sidebar"
          >
            <Menu aria-hidden="true" />
          </button>
          <div className={styles.topbarBrand}>
            <BrandMark to="/app" />
          </div>
          <div className={styles.userChip}>
            <NotificationBell />
            <div className={styles.userText}>
              <span className={styles.userName}>{user.full_name}</span>
              <span className={styles.userRole}>{humanizeConstant(user.role)}</span>
            </div>
            <span className={styles.avatar} aria-hidden="true">
              {initials}
            </span>
          </div>
        </header>
        <main id="main-content" className={styles.content}>
          <Outlet />
        </main>
      </div>
    </div>
  )
}
