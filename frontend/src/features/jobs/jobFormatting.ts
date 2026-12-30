/** Display helpers for jobs. */
import type { JobEmploymentType, Salary, Workplace } from './types'

export const WORKPLACE_LABELS: Record<Workplace, string> = {
  REMOTE: 'Remote',
  HYBRID: 'Hybrid',
  ONSITE: 'On-site',
  UNKNOWN: 'Workplace not stated',
}

export const EMPLOYMENT_LABELS: Record<JobEmploymentType, string> = {
  FULL_TIME: 'Full-time',
  PART_TIME: 'Part-time',
  CONTRACT: 'Contract',
  INTERNSHIP: 'Internship',
}

const DAY_MS = 24 * 60 * 60 * 1000

/** "Today", "3 days ago", "2 weeks ago", or a date for older posts. */
export function formatPostedAgo(isoTimestamp: string | null, now: number = Date.now()): string {
  if (!isoTimestamp) return 'Date not given'
  const days = Math.floor((now - new Date(isoTimestamp).getTime()) / DAY_MS)
  if (days <= 0) return 'Posted today'
  if (days === 1) return 'Posted yesterday'
  if (days < 14) return `Posted ${days} days ago`
  if (days < 60) return `Posted ${Math.floor(days / 7)} weeks ago`
  return `Posted ${new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' }).format(new Date(isoTimestamp))}`
}

/** "INR 30,00,000 – 45,00,000 per year" (only what the source published). */
export function formatSalary(salary: Salary | null): string | null {
  if (!salary || (salary.minimum === null && salary.maximum === null)) return null
  const format = (amount: number) => formatAmount(amount, salary.currency)
  const range =
    salary.minimum !== null && salary.maximum !== null && salary.minimum !== salary.maximum
      ? `${format(salary.minimum)} – ${format(salary.maximum)}`
      : format((salary.minimum ?? salary.maximum) as number)
  const interval = salary.interval?.includes('year')
    ? ' per year'
    : salary.interval?.includes('month')
      ? ' per month'
      : salary.interval?.includes('hour')
        ? ' per hour'
        : ''
  return `${range}${interval}`
}

/** Formats with the currency symbol when the code is valid, else "1,000 XYZ". */
function formatAmount(amount: number, currency: string | null): string {
  if (currency) {
    try {
      return new Intl.NumberFormat(undefined, { style: 'currency', currency, maximumFractionDigits: 0 }).format(amount)
    } catch {
      return `${new Intl.NumberFormat().format(amount)} ${currency}`
    }
  }
  return new Intl.NumberFormat().format(amount)
}

/** True for a full http(s) web address, the only kind the API accepts. */
export function isWebAddress(value: string): boolean {
  try {
    const url = new URL(value.trim())
    return (url.protocol === 'https:' || url.protocol === 'http:') && url.hostname.length > 0
  } catch {
    return false
  }
}
