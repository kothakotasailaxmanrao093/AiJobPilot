/** IANA timezone helpers. Daily automation runs in the user's own timezone. */

/** The browser's timezone, e.g. "Asia/Kolkata"; "UTC" if it cannot be read. */
export function detectTimezone(): string {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'
  } catch {
    return 'UTC'
  }
}

/** All timezones the browser knows, for pickers. */
export function listTimezones(): string[] {
  const zones = typeof Intl.supportedValuesOf === 'function' ? Intl.supportedValuesOf('timeZone') : []
  return zones.includes('UTC') ? zones : ['UTC', ...zones]
}
