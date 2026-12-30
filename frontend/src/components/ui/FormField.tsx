/**
 * Accessible form fields. Each wires its label, hint and error message to the
 * control with ids, so screen readers announce them together.
 */
import { Eye, EyeOff } from 'lucide-react'
import { X } from 'lucide-react'
import {
  type InputHTMLAttributes,
  type KeyboardEvent,
  type ReactNode,
  type SelectHTMLAttributes,
  type TextareaHTMLAttributes,
  useId,
  useState,
} from 'react'
import styles from './FormField.module.css'

interface FieldFrameProps {
  label: ReactNode
  hint?: string
  error?: string
  children: (ids: { controlId: string; describedBy: string | undefined }) => ReactNode
}

function FieldFrame({ label, hint, error, children }: FieldFrameProps) {
  const controlId = useId()
  const hintId = `${controlId}-hint`
  const errorId = `${controlId}-error`
  const describedBy = [hint && hintId, error && errorId].filter(Boolean).join(' ') || undefined
  return (
    <div className={styles.field}>
      <label htmlFor={controlId} className={styles.label}>
        {label}
      </label>
      {children({ controlId, describedBy })}
      {hint && !error && (
        <p id={hintId} className={styles.hint}>
          {hint}
        </p>
      )}
      {error && (
        <p id={errorId} className={styles.error} role="alert">
          {error}
        </p>
      )}
    </div>
  )
}

interface TextFieldProps extends Omit<InputHTMLAttributes<HTMLInputElement>, 'id'> {
  label: ReactNode
  hint?: string
  error?: string
}

export function TextField({ label, hint, error, className, ...inputProps }: TextFieldProps) {
  return (
    <FieldFrame label={label} hint={hint} error={error}>
      {({ controlId, describedBy }) => (
        <input
          {...inputProps}
          id={controlId}
          className={[styles.control, className].filter(Boolean).join(' ')}
          aria-invalid={Boolean(error)}
          aria-describedby={describedBy}
        />
      )}
    </FieldFrame>
  )
}

export function PasswordField({ label, hint, error, ...inputProps }: Omit<TextFieldProps, 'type'>) {
  const [isVisible, setIsVisible] = useState(false)
  return (
    <FieldFrame label={label} hint={hint} error={error}>
      {({ controlId, describedBy }) => (
        <div className={styles.passwordWrapper}>
          <input
            {...inputProps}
            id={controlId}
            type={isVisible ? 'text' : 'password'}
            className={`${styles.control} ${styles.passwordControl}`}
            aria-invalid={Boolean(error)}
            aria-describedby={describedBy}
          />
          <button
            type="button"
            className={styles.revealButton}
            onClick={() => setIsVisible((visible) => !visible)}
            aria-label={isVisible ? 'Hide password' : 'Show password'}
            aria-pressed={isVisible}
          >
            {isVisible ? <EyeOff aria-hidden="true" /> : <Eye aria-hidden="true" />}
          </button>
        </div>
      )}
    </FieldFrame>
  )
}

interface SelectFieldProps extends Omit<SelectHTMLAttributes<HTMLSelectElement>, 'id'> {
  label: string
  hint?: string
  error?: string
  options: Array<{ value: string; label: string }>
}

export function SelectField({ label, hint, error, options, ...selectProps }: SelectFieldProps) {
  return (
    <FieldFrame label={label} hint={hint} error={error}>
      {({ controlId, describedBy }) => (
        <select
          {...selectProps}
          id={controlId}
          className={styles.control}
          aria-invalid={Boolean(error)}
          aria-describedby={describedBy}
        >
          {options.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      )}
    </FieldFrame>
  )
}

interface TextAreaFieldProps extends Omit<TextareaHTMLAttributes<HTMLTextAreaElement>, 'id'> {
  label: ReactNode
  hint?: string
  error?: string
}

export function TextAreaField({ label, hint, error, rows = 4, ...textareaProps }: TextAreaFieldProps) {
  return (
    <FieldFrame label={label} hint={hint} error={error}>
      {({ controlId, describedBy }) => (
        <textarea
          {...textareaProps}
          rows={rows}
          id={controlId}
          className={`${styles.control} ${styles.textarea}`}
          aria-invalid={Boolean(error)}
          aria-describedby={describedBy}
        />
      )}
    </FieldFrame>
  )
}

interface CheckboxFieldProps extends Omit<InputHTMLAttributes<HTMLInputElement>, 'id' | 'type'> {
  label: ReactNode
  description?: ReactNode
}

/** A checkbox with its label to the right; the whole row is clickable. */
export function CheckboxField({ label, description, ...inputProps }: CheckboxFieldProps) {
  const controlId = useId()
  return (
    <div className={styles.checkboxRow}>
      <input {...inputProps} id={controlId} type="checkbox" className={styles.checkbox} />
      <label htmlFor={controlId} className={styles.checkboxLabel}>
        <span className={styles.label}>{label}</span>
        {description && <span className={styles.checkboxDescription}>{description}</span>}
      </label>
    </div>
  )
}

interface TagListFieldProps {
  label: ReactNode
  hint?: string
  error?: string
  values: string[]
  onChange: (values: string[]) => void
  placeholder?: string
  maxItems?: number
  maxLength?: number
}

/**
 * A list of short values ("Python", "Bengaluru") edited as removable chips.
 * Enter or comma adds what was typed; duplicates (any case) are ignored.
 */
export function TagListField({
  label,
  hint,
  error,
  values,
  onChange,
  placeholder,
  maxItems = 100,
  maxLength = 60,
}: TagListFieldProps) {
  const [draft, setDraft] = useState('')

  function addDraft() {
    const value = draft.replace(/,/g, ' ').replace(/\s+/g, ' ').trim()
    setDraft('')
    if (!value || values.length >= maxItems) return
    if (values.some((existing) => existing.toLowerCase() === value.toLowerCase())) return
    onChange([...values, value])
  }

  function handleKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === 'Enter' || event.key === ',') {
      event.preventDefault()
      addDraft()
    } else if (event.key === 'Backspace' && draft === '' && values.length > 0) {
      onChange(values.slice(0, -1))
    }
  }

  return (
    <FieldFrame label={label} hint={hint} error={error}>
      {({ controlId, describedBy }) => (
        <div className={styles.tagBox}>
          {values.length > 0 && (
            <ul className={styles.tagList}>
              {values.map((value) => (
                <li key={value} className={styles.tag}>
                  {value}
                  <button
                    type="button"
                    className={styles.tagRemove}
                    aria-label={`Remove ${value}`}
                    onClick={() => onChange(values.filter((item) => item !== value))}
                  >
                    <X aria-hidden="true" />
                  </button>
                </li>
              ))}
            </ul>
          )}
          <input
            id={controlId}
            className={styles.control}
            value={draft}
            maxLength={maxLength}
            placeholder={values.length >= maxItems ? `Limit of ${maxItems} reached` : placeholder}
            disabled={values.length >= maxItems}
            aria-invalid={Boolean(error)}
            aria-describedby={describedBy}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={handleKeyDown}
            onBlur={addDraft}
          />
        </div>
      )}
    </FieldFrame>
  )
}
