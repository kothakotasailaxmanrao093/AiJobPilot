import { BadgeCheck, Brain, Gauge, ShieldCheck } from 'lucide-react'
import { Link } from 'react-router-dom'
import { BrandMark } from '../../../components/layout/BrandMark'
import { CURRENT_YEAR } from '../../../lib/formatters'
import { useAuth } from '../../auth/context/authContext'
import styles from './LandingPage.module.css'

const FEATURES = [
  {
    icon: Brain,
    title: 'Explainable matching',
    description: 'Every job gets a score with the reasons behind it: matching skills, gaps, and fit with your preferences.',
  },
  {
    icon: BadgeCheck,
    title: 'Only verified facts',
    description: 'Applications use details you have confirmed. JobPilot never invents experience or qualifications.',
  },
  {
    icon: Gauge,
    title: 'You set the limits',
    description: 'Daily caps, minimum match score, excluded companies. Pause or stop automation at any time.',
  },
  {
    icon: ShieldCheck,
    title: 'Plays by the rules',
    description: 'Uses official APIs and permitted integrations. When a site needs you, JobPilot stops and asks.',
  },
]

export function LandingPage() {
  const { status } = useAuth()
  const isSignedIn = status === 'authenticated'

  return (
    <div className={styles.page}>
      <header className={styles.header}>
        <BrandMark />
        <nav className={styles.headerActions} aria-label="Account">
          {isSignedIn ? (
            <Link to="/app" className={styles.primaryLink}>
              Open dashboard
            </Link>
          ) : (
            <>
              <Link to="/register" className={styles.secondaryLink}>
                Have an invite?
              </Link>
              <Link to="/login" className={styles.primaryLink}>
                Sign in
              </Link>
            </>
          )}
        </nav>
      </header>

      <main id="main-content">
        <section className={styles.hero}>
          <p className={styles.eyebrow}>Job search automation, done responsibly</p>
          <h1 className={styles.heroTitle}>
            Find the right roles. Apply without the busywork.
            <span className={styles.heroAccent}> Stay in control.</span>
          </h1>
          <p className={styles.heroText}>
            JobPilot AI discovers jobs that fit your profile, explains every match, and prepares
            accurate applications from information you have verified.
          </p>
          <div className={styles.heroActions}>
            <Link to={isSignedIn ? '/app' : '/login'} className={styles.primaryLinkLarge}>
              {isSignedIn ? 'Go to your dashboard' : 'Sign in'}
            </Link>
          </div>
        </section>

        <section className={styles.features} aria-labelledby="features-title">
          <h2 id="features-title" className="visually-hidden">
            Why JobPilot
          </h2>
          {FEATURES.map((feature) => (
            <article key={feature.title} className={styles.feature}>
              <span className={styles.featureIcon} aria-hidden="true">
                <feature.icon />
              </span>
              <h3 className={styles.featureTitle}>{feature.title}</h3>
              <p className={styles.featureText}>{feature.description}</p>
            </article>
          ))}
        </section>
      </main>

      <footer className={styles.footer}>© {CURRENT_YEAR} JobPilot AI</footer>
    </div>
  )
}
