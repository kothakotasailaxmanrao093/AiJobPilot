/** Helpers shared by frontend tests. Network calls are always mocked; nothing hits a real API. */
import { render } from '@testing-library/react'
import type { ReactElement } from 'react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { vi } from 'vitest'
import { AuthContext, type AuthContextValue } from '../features/auth/context/authContext'
import type { User } from '../features/auth/types'

export function buildUser(overrides: Partial<User> = {}): User {
  return {
    id: '64b000000000000000000001',
    email: 'ada@example.com',
    full_name: 'Ada Lovelace',
    role: 'USER',
    status: 'ACTIVE',
    timezone: 'Europe/London',
    created_at: '2026-01-05T10:00:00Z',
    last_login_at: null,
    ...overrides,
  }
}

export function buildAuthValue(overrides: Partial<AuthContextValue> = {}): AuthContextValue {
  return {
    status: 'authenticated',
    user: buildUser(),
    login: vi.fn(),
    register: vi.fn(),
    logout: vi.fn().mockResolvedValue(undefined),
    setCurrentUser: vi.fn(),
    ...overrides,
  }
}

/** Render `element` at `path`, with extra routes to observe navigation. */
export function renderWithAuth(
  element: ReactElement,
  { auth = buildAuthValue(), path = '/', routePath = path }: { auth?: AuthContextValue; path?: string; routePath?: string } = {},
) {
  return render(
    <AuthContext.Provider value={auth}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path={routePath} element={element} />
          <Route path="/app" element={<p>Dashboard route</p>} />
          <Route path="/login" element={<p>Login route</p>} />
        </Routes>
      </MemoryRouter>
    </AuthContext.Provider>,
  )
}

/** A fetch Response with a JSON body. */
export function jsonResponse(status: number, body: unknown): Response {
  return new Response(body === undefined ? null : JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

type RouteHandler = (init: RequestInit) => Response | Promise<Response>

/**
 * A fetch mock that answers by "METHOD /path" (query string ignored), e.g.
 * `{ 'GET /api/v1/profile': () => jsonResponse(200, profile) }`. Unknown
 * routes fail the test loudly instead of hanging.
 */
export function routeFetch(routes: Record<string, RouteHandler>) {
  const fetchMock = vi.fn(async (url: string, init: RequestInit = {}) => {
    const key = `${init.method ?? 'GET'} ${url.split('?')[0]}`
    const handler = routes[key]
    if (!handler) throw new Error(`Unexpected request: ${key}`)
    return handler(init)
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}
