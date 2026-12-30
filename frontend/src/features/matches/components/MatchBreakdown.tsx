/**
 * Why a job scored what it did: each factor with its weight and reason, the
 * eligibility checks, and which of the posting's skills the user has.
 */
import { CheckCircle2, CircleHelp, CircleMinus, XCircle } from 'lucide-react'
import { type ReactNode, useId } from 'react'
import { Badge } from '../../../components/ui/Feedback'
import { CHECK_STATUS_TEXT, FACTOR_STATUS_TEXT } from '../matchPresentation'
import type { CheckStatus, FactorStatus, MatchExplanation } from '../types'
import styles from './Matches.module.css'

const FACTOR_ICONS: Record<FactorStatus, ReactNode> = {
  MATCH: <CheckCircle2 className={styles.iconMatch} aria-hidden="true" />,
  PARTIAL: <CircleMinus className={styles.iconPartial} aria-hidden="true" />,
  MISS: <XCircle className={styles.iconMiss} aria-hidden="true" />,
  UNKNOWN: <CircleHelp className={styles.iconUnknown} aria-hidden="true" />,
}

const CHECK_ICONS: Record<CheckStatus, ReactNode> = {
  PASS: FACTOR_ICONS.MATCH,
  FAIL: FACTOR_ICONS.MISS,
  UNKNOWN: FACTOR_ICONS.UNKNOWN,
}

export function MatchBreakdown({ match }: { match: MatchExplanation }) {
  const idPrefix = useId()
  return (
    <div className={styles.breakdown}>
      <section aria-labelledby={`${idPrefix}-factors`}>
        <h3 id={`${idPrefix}-factors`} className={styles.sectionTitle}>
          What the score is made of
        </h3>
        <ul className={styles.factorList}>
          {match.factors.map((factor) => (
            <li key={factor.key} className={styles.factor}>
              {FACTOR_ICONS[factor.status]}
              <div className={styles.factorBody}>
                <p className={styles.factorHeading}>
                  <span className={styles.factorLabel}>{factor.label}</span>
                  <span className={styles.factorStatus}>
                    {FACTOR_STATUS_TEXT[factor.status]} · {factor.weight}% of score
                  </span>
                </p>
                <div className={styles.bar} aria-hidden="true">
                  <div
                    className={`${styles.barFill} ${styles[`bar${factor.status}`]}`}
                    style={{ width: `${factor.status === 'UNKNOWN' ? 50 : Math.round(factor.score * 100)}%` }}
                  />
                </div>
                <p className={styles.reason}>{factor.reason}</p>
              </div>
            </li>
          ))}
        </ul>
        <p className={styles.footnote}>Anything a posting does not state counts as half, so it neither helps nor hurts.</p>
      </section>

      {(match.matched_skills.length > 0 || match.missing_skills.length > 0) && (
        <section aria-labelledby={`${idPrefix}-skills`}>
          <h3 id={`${idPrefix}-skills`} className={styles.sectionTitle}>
            Skills in the posting
          </h3>
          <div className={styles.skillGroups}>
            {match.matched_skills.length > 0 && (
              <div>
                <p className={styles.skillCaption}>You have</p>
                <div className={styles.chips}>
                  {match.matched_skills.map((skill) => (
                    <Badge key={skill} tone="success">
                      {skill}
                    </Badge>
                  ))}
                </div>
              </div>
            )}
            {match.missing_skills.length > 0 && (
              <div>
                <p className={styles.skillCaption}>Not in your profile</p>
                <div className={styles.chips}>
                  {match.missing_skills.map((skill) => (
                    <Badge key={skill}>{skill}</Badge>
                  ))}
                </div>
              </div>
            )}
          </div>
        </section>
      )}

      <section aria-labelledby={`${idPrefix}-checks`}>
        <h3 id={`${idPrefix}-checks`} className={styles.sectionTitle}>
          Your preferences
        </h3>
        <ul className={styles.checkList}>
          {match.checks.map((check) => (
            <li key={check.key} className={styles.check}>
              {CHECK_ICONS[check.status]}
              <p>
                <span className={styles.factorLabel}>{check.label}:</span>{' '}
                <span className="visually-hidden">{CHECK_STATUS_TEXT[check.status]}. </span>
                {check.reason}
              </p>
            </li>
          ))}
        </ul>
      </section>
    </div>
  )
}
