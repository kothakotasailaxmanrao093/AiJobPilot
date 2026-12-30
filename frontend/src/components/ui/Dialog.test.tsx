import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { describe, expect, it } from 'vitest'
import { Dialog } from './Dialog'

function DialogWithInput() {
  const [value, setValue] = useState('')
  // A new onClose on every render, as most callers write it.
  return (
    <Dialog isOpen title="Rename" onClose={() => setValue('')}>
      <label>
        Name
        <input value={value} onChange={(event) => setValue(event.target.value)} />
      </label>
    </Dialog>
  )
}

describe('Dialog', () => {
  it('keeps focus in the field while typing', async () => {
    render(<DialogWithInput />)
    const input = screen.getByLabelText('Name')
    await userEvent.click(input)
    await userEvent.type(input, 'hello')
    expect(input).toHaveValue('hello')
    expect(input).toHaveFocus()
  })
})
