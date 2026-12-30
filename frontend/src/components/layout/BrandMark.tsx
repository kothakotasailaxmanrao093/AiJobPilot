import { Link } from 'react-router-dom'
import styles from './BrandMark.module.css'

/** The JobPilot logo: a stylised flight path. */
export function BrandMark({ to = '/', inverted = false }: { to?: string; inverted?: boolean }) {
  return (
    <Link to={to} className={`${styles.brand} ${inverted ? styles.inverted : ''}`} aria-label="JobPilot AI home">
      <svg className={styles.logo} viewBox="0 0 32 32" aria-hidden="true">
        <rect width="32" height="32" rx="9" fill="var(--color-brand-600)" />
        <path d="M8 21.5 L15 15 L18.5 18.5 L24.5 10.5" stroke="#fff" strokeWidth="2.6" fill="none" strokeLinecap="round" strokeLinejoin="round" />
        <circle cx="24.5" cy="10.5" r="2.4" fill="#fff" />
      </svg>
      <span className={styles.wordmark}>
        JobPilot <span className={styles.accent}>AI</span>
      </span>
    </Link>
  )
}
