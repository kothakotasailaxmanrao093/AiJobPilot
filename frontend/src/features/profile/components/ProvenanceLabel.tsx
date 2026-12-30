/**
 * A field label that says where the saved value came from. Values accepted
 * from a resume are marked, so the user always knows what they typed versus
 * what JobPilot found (and they confirmed).
 */
import { Badge } from '../../../components/ui/Feedback'
import { formatDate } from '../../../lib/formatters'
import type { FieldProvenance } from '../types'
import styles from './ProvenanceLabel.module.css'

export function ProvenanceLabel({ text, provenance }: { text: string; provenance?: FieldProvenance }) {
  return (
    <span className={styles.label}>
      {text}
      {provenance?.source === 'RESUME_EXTRACTION' && (
        <span title={`Accepted from a resume on ${formatDate(provenance.verified_at)}`}>
          <Badge tone="info">From resume</Badge>
        </span>
      )}
    </span>
  )
}
