/**
 * Applications marked as applied, per week, for the last eight weeks.
 *
 * One series, so no legend. Each column shows its exact count on hover or
 * keyboard focus, and the same numbers are available as a table.
 */
import { useState } from 'react'
import type { WeekCount } from '../api/dashboardApi'
import styles from './WeeklyAppliedChart.module.css'

function weekLabel(isoDate: string): string {
  // Dates are plain calendar days; format them in UTC so no timezone shifts them.
  return new Date(`${isoDate}T00:00:00Z`).toLocaleDateString(undefined, {
    day: 'numeric',
    month: 'short',
    timeZone: 'UTC',
  })
}

function countText(count: number): string {
  return `${count} ${count === 1 ? 'application' : 'applications'}`
}

export function WeeklyAppliedChart({ weeks }: { weeks: WeekCount[] }) {
  const [showTable, setShowTable] = useState(false)
  const highest = Math.max(1, ...weeks.map((week) => week.submitted))

  return (
    <figure className={styles.figure}>
      <figcaption className={styles.caption}>
        <span>Applied per week</span>
        <button type="button" className={styles.toggle} onClick={() => setShowTable((value) => !value)}>
          {showTable ? 'Show chart' : 'Show table'}
        </button>
      </figcaption>

      {showTable ? (
        <table className={styles.table}>
          <thead>
            <tr>
              <th scope="col">Week starting</th>
              <th scope="col">Applied</th>
            </tr>
          </thead>
          <tbody>
            {weeks.map((week) => (
              <tr key={week.week_start}>
                <td>{weekLabel(week.week_start)}</td>
                <td>{week.submitted}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <div className={styles.plot}>
          <div className={styles.axis} aria-hidden="true">
            <span>{highest}</span>
            <span>0</span>
          </div>
          <ul className={styles.columns}>
            {weeks.map((week) => {
              const label = `Week of ${weekLabel(week.week_start)}: ${countText(week.submitted)}`
              return (
                <li key={week.week_start} className={styles.column} tabIndex={0} aria-label={label}>
                  <span className={styles.tooltip} aria-hidden="true">
                    <strong>{week.submitted}</strong> · week of {weekLabel(week.week_start)}
                  </span>
                  <span className={styles.track}>
                    {week.submitted > 0 && (
                      <span className={styles.bar} style={{ height: `${(week.submitted / highest) * 100}%` }} />
                    )}
                  </span>
                  <span className={styles.weekLabel} aria-hidden="true">
                    {weekLabel(week.week_start)}
                  </span>
                </li>
              )
            })}
          </ul>
        </div>
      )}
    </figure>
  )
}
