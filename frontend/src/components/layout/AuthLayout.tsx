/**
 * Frame for sign-in, sign-up and password pages: a brand panel beside the
 * form on large screens, the form alone (full width) on phones.
 */
import { CheckCircle2 } from 'lucide-react'
import type { ReactNode } from 'react'
import { CURRENT_YEAR } from '../../lib/formatters'
import { BrandMark } from './BrandMark'
import styles from './AuthLayout.module.css'

const VALUE_POINTS = [
  'Finds roles that fit your verified profile',
  'Explains every match, and every rejection',
  'Applies only where it is allowed, and never invents facts',
]

interface AuthLayoutProps {
  title: string
  subtitle: string
  children: ReactNode
  footer?: ReactNode
}

export function AuthLayout({ title, subtitle, children, footer }: AuthLayoutProps) {
  return (
    <div className={styles.layout}>
      <aside className={styles.brandPanel}>
        <BrandMark inverted />
        <div className={styles.pitch}>
          <h2 className={styles.pitchTitle}>Your job search, on autopilot. You stay in control.</h2>
          <ul className={styles.points}>
            {VALUE_POINTS.map((point) => (
              <li key={point}>
                <CheckCircle2 aria-hidden="true" />
                {point}
              </li>
            ))}
          </ul>
        </div>
        <p className={styles.legal}>© {CURRENT_YEAR} JobPilot AI</p>
      </aside>

      <main className={styles.formPanel} id="main-content">
        <div className={styles.mobileBrand}>
          <BrandMark />
        </div>
        <div className={styles.formContainer}>
          <h1 className={styles.title}>{title}</h1>
          <p className={styles.subtitle}>{subtitle}</p>
          {children}
          {footer && <div className={styles.footer}>{footer}</div>}
        </div>
      </main>
    </div>
  )
}
