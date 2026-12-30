/** Points out profile gaps that make matching less accurate, with links to fix them. */
import { Link } from 'react-router-dom'
import { Alert } from '../../../components/ui/Feedback'
import { MISSING_INPUT_HINTS } from '../matchPresentation'
import type { MissingInput } from '../types'

export function MissingInputsAlert({ missing }: { missing: MissingInput[] }) {
  if (missing.length === 0) return null
  return (
    <Alert tone="info" title="Make your matches more accurate">
      Add{' '}
      {missing.map((input, index) => {
        const hint = MISSING_INPUT_HINTS[input]
        const separator = index === 0 ? '' : index === missing.length - 1 ? ' and ' : ', '
        return (
          <span key={input}>
            {separator}
            {hint.text} (<Link to={hint.link}>{hint.linkText}</Link>)
          </span>
        )
      })}
      .
    </Alert>
  )
}
