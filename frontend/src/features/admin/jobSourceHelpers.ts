/** Pure helpers for the Job sources admin page (kept apart for fast refresh and tests). */
import type { BoardProvider } from '../jobs/types'
import type { SyncResult } from './api/adminApi'

export type SyncMessage = { tone: 'success' | 'danger' | 'info'; text: string }

/** Plain-language summary of one sync, e.g. "Acme: 12 open jobs (3 new, 1 closed)." */
export function describeSyncResult(result: SyncResult): SyncMessage {
  const name = result.source.company_name
  if (!result.succeeded) return { tone: 'danger', text: `${name}: sync failed. ${result.error ?? ''}`.trim() }
  return {
    tone: 'success',
    text: `${name}: ${result.source.sync.jobs_active} open jobs (${result.added} new, ${result.closed} closed).`,
  }
}

// Where each provider's board name sits in its careers-page links.
const BOARD_URL_PATTERNS: RegExp[] = [
  /^(?:https?:\/\/)?(?:job-boards\.greenhouse\.io|boards\.greenhouse\.io|jobs\.lever\.co)\/([^/?#\s]+)/i,
  /^(?:https?:\/\/)?jobs\.ashbyhq\.com\/([^/?#\s]+)/i,
  /^(?:https?:\/\/)?apply\.workable\.com\/([^/?#\s]+)/i,
  /^(?:https?:\/\/)?(?:careers|jobs)\.smartrecruiters\.com\/([^/?#\s]+)/i,
  /^(?:https?:\/\/)?([a-z0-9-]+)\.recruitee\.com(?:[/?#]|$)/i,
]

/** Example careers-page address for each provider, shown as a hint. */
export const BOARD_URL_EXAMPLES: Record<BoardProvider, string> = {
  GREENHOUSE: 'job-boards.greenhouse.io/acme',
  LEVER: 'jobs.lever.co/acme',
  ASHBY: 'jobs.ashbyhq.com/acme',
  WORKABLE: 'apply.workable.com/acme',
  SMARTRECRUITERS: 'careers.smartrecruiters.com/acme',
  RECRUITEE: 'acme.recruitee.com',
}

/** "https://boards.greenhouse.io/acme/jobs/1", "acme.recruitee.com" or "acme" -> "acme". */
export function extractBoardToken(input: string): string {
  const trimmed = input.trim()
  for (const pattern of BOARD_URL_PATTERNS) {
    const match = trimmed.match(pattern)
    if (match) return match[1].toLowerCase()
  }
  return trimmed.toLowerCase()
}
