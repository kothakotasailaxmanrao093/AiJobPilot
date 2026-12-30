/** Display formatting shared across screens. */

/** Read once at load; used in footers. */
export const CURRENT_YEAR = new Date().getFullYear()

const dateTimeFormatter = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })
const dateFormatter = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' })

export function formatDateTime(isoTimestamp: string | null | undefined): string {
  return isoTimestamp ? dateTimeFormatter.format(new Date(isoTimestamp)) : '—'
}

export function formatDate(isoTimestamp: string | null | undefined): string {
  return isoTimestamp ? dateFormatter.format(new Date(isoTimestamp)) : '—'
}

/** "SUPER_ADMIN" -> "Super admin" */
export function humanizeConstant(value: string): string {
  const words = value.toLowerCase().split('_').join(' ')
  return words.charAt(0).toUpperCase() + words.slice(1)
}
