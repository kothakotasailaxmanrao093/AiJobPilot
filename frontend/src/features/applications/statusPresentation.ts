/** Labels and tones for application statuses. */
import type { Tone } from '../../components/ui/Feedback'
import type { ApplicationStatus } from './types'

export const STATUS_LABELS: Record<ApplicationStatus, string> = {
  PREPARED: 'Draft',
  APPROVED: 'Ready to apply',
  SUBMITTED: 'Applied',
  INTERVIEWING: 'Interviewing',
  OFFER: 'Offer',
  REJECTED: 'Rejected',
  WITHDRAWN: 'Withdrawn',
}

export const STATUS_TONES: Record<ApplicationStatus, Tone> = {
  PREPARED: 'neutral',
  APPROVED: 'info',
  SUBMITTED: 'info',
  INTERVIEWING: 'warning',
  OFFER: 'success',
  REJECTED: 'danger',
  WITHDRAWN: 'neutral',
}

/** List filters, each a group of statuses. */
export const STATUS_GROUPS = {
  active: { label: 'To do', statuses: ['PREPARED', 'APPROVED'] as ApplicationStatus[] },
  applied: { label: 'Applied', statuses: ['SUBMITTED', 'INTERVIEWING', 'OFFER'] as ApplicationStatus[] },
  closed: { label: 'Closed', statuses: ['REJECTED', 'WITHDRAWN'] as ApplicationStatus[] },
  all: { label: 'All', statuses: [] as ApplicationStatus[] },
} as const

export type StatusGroup = keyof typeof STATUS_GROUPS
