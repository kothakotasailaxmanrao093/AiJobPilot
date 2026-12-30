/** A match score (0-100) with its band, e.g. "82 Strong fit". */
import { scoreLabel, scoreTone } from '../matchPresentation'
import styles from './Matches.module.css'

export function ScoreBadge({ score, size = 'md' }: { score: number; size?: 'md' | 'lg' }) {
  return (
    <div
      className={`${styles.score} ${styles[scoreTone(score)]} ${size === 'lg' ? styles.scoreLarge : ''}`}
      role="img"
      aria-label={`Match score ${score} out of 100: ${scoreLabel(score).toLowerCase()}`}
    >
      <span className={styles.scoreValue}>{score}</span>
      <span className={styles.scoreLabel}>{scoreLabel(score)}</span>
    </div>
  )
}
