/**
 * Owns the signed-in session.
 *
 * The access token lives only in memory (a ref). On page load the session is
 * restored by calling /auth/refresh, which uses the httpOnly cookie. Concurrent
 * 401s share one refresh request instead of racing.
 */
import { type ReactNode, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { registerAuthHandlers } from '../../../lib/api/httpClient'
import { authApi } from '../api/authApi'
import type { AuthResponse, LoginInput, RegisterInput, User } from '../types'
import { AuthContext, type AuthContextValue, type AuthStatus } from './authContext'

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus>('restoring')
  const [user, setUser] = useState<User | null>(null)
  const accessTokenRef = useRef<string | null>(null)
  const refreshInFlightRef = useRef<Promise<boolean> | null>(null)

  const applySession = useCallback((session: AuthResponse): User => {
    accessTokenRef.current = session.access_token
    setUser(session.user)
    setStatus('authenticated')
    return session.user
  }, [])

  const clearSession = useCallback(() => {
    accessTokenRef.current = null
    setUser(null)
    setStatus('anonymous')
  }, [])

  const refreshAccessToken = useCallback((): Promise<boolean> => {
    refreshInFlightRef.current ??= authApi
      .refresh()
      .then((session) => {
        applySession(session)
        return true
      })
      .catch(() => {
        clearSession()
        return false
      })
      .finally(() => {
        refreshInFlightRef.current = null
      })
    return refreshInFlightRef.current
  }, [applySession, clearSession])

  useEffect(() => {
    registerAuthHandlers({ getAccessToken: () => accessTokenRef.current, refreshAccessToken })
    void refreshAccessToken()
    return () => registerAuthHandlers(null)
  }, [refreshAccessToken])

  const value = useMemo<AuthContextValue>(
    () => ({
      status,
      user,
      login: async (input: LoginInput) => applySession(await authApi.login(input)),
      register: async (input: RegisterInput) => applySession(await authApi.register(input)),
      logout: async () => {
        try {
          await authApi.logout()
        } finally {
          clearSession()
        }
      },
      setCurrentUser: setUser,
    }),
    [status, user, applySession, clearSession],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
