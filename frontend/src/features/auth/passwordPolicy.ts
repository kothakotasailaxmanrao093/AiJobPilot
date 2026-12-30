/**
 * Client-side mirror of the backend password policy, for instant feedback.
 * The backend remains the authority and re-checks everything.
 */
export const MINIMUM_PASSWORD_LENGTH = 10
export const MAXIMUM_PASSWORD_LENGTH = 128

export function findPasswordProblem(password: string, email: string): string | null {
  if (password.length < MINIMUM_PASSWORD_LENGTH)
    return `Use at least ${MINIMUM_PASSWORD_LENGTH} characters.`
  if (password.length > MAXIMUM_PASSWORD_LENGTH)
    return `Use at most ${MAXIMUM_PASSWORD_LENGTH} characters.`
  if (email && password.trim().toLowerCase() === email.trim().toLowerCase())
    return 'Password must not be your email address.'
  if (new Set(password).size < 4) return 'Password is too repetitive.'
  return null
}

