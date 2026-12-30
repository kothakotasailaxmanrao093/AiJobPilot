/** Copies text to the clipboard and says "Copied" for a moment. */
import { Copy } from 'lucide-react'
import { useState } from 'react'
import { Button } from '../../../components/ui/Button'

export function CopyButton({ text, label, iconOnly = false }: { text: string; label: string; iconOnly?: boolean }) {
  const [copied, setCopied] = useState(false)
  async function copy() {
    try {
      await navigator.clipboard.writeText(text)
      setCopied(true)
      setTimeout(() => setCopied(false), 1500)
    } catch {
      setCopied(false)
    }
  }
  return (
    <Button variant={iconOnly ? 'ghost' : 'secondary'} size="sm" leadingIcon={<Copy />} onClick={copy} aria-label={iconOnly ? label : undefined}>
      {iconOnly ? (copied ? 'Copied' : 'Copy') : copied ? 'Copied' : label}
    </Button>
  )
}
