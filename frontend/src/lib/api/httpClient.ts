/**
 * The single HTTP client every feature uses to talk to the backend.
 *
 * - Adds the access token (kept in memory only, never in localStorage).
 * - On a 401, asks the auth layer to refresh the session once, then retries.
 * - Turns every failure into an ApiError.
 * - Sends FormData as multipart (file uploads) and can return a Blob (downloads).
 *
 * The auth layer plugs in through `registerAuthHandlers`, so this module does
 * not depend on any feature code.
 */
import { API_V1_PATH, apiBaseUrl } from '../../config/env'
import { ApiError } from './apiError'

type HttpMethod = 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE'
/** Arrays repeat the key: { status: ['A', 'B'] } -> ?status=A&status=B */
type QueryValue = string | number | boolean | null | undefined | readonly string[]

export interface RequestOptions {
  method?: HttpMethod
  /** JSON-serialisable data, or FormData for file uploads. */
  body?: unknown
  /** 'blob' for file downloads. Default 'json'. */
  responseType?: 'json' | 'blob'
  query?: Record<string, QueryValue>
  /** Send the access token and refresh on 401. Default true. */
  authenticated?: boolean
  signal?: AbortSignal
}

export interface AuthHandlers {
  getAccessToken: () => string | null
  /** Try to obtain a new access token; resolve true on success. */
  refreshAccessToken: () => Promise<boolean>
}

let authHandlers: AuthHandlers | null = null

export function registerAuthHandlers(handlers: AuthHandlers | null): void {
  authHandlers = handlers
}

export async function apiRequest<ResponseBody>(
  path: string,
  options: RequestOptions = {},
): Promise<ResponseBody> {
  const authenticated = options.authenticated ?? true
  let response = await send(path, options, authenticated)

  if (response.status === 401 && authenticated && authHandlers) {
    const refreshed = await authHandlers.refreshAccessToken()
    if (refreshed) response = await send(path, options, authenticated)
  }

  if (!response.ok) throw await ApiError.fromResponse(response)
  if (response.status === 204) return undefined as ResponseBody
  if (options.responseType === 'blob') return (await response.blob()) as ResponseBody
  return (await response.json()) as ResponseBody
}

async function send(path: string, options: RequestOptions, authenticated: boolean): Promise<Response> {
  const headers: Record<string, string> = { Accept: 'application/json' }
  const isFormData = options.body instanceof FormData
  // For FormData the browser sets Content-Type itself, with the multipart boundary.
  if (options.body !== undefined && !isFormData) headers['Content-Type'] = 'application/json'
  const accessToken = authenticated ? authHandlers?.getAccessToken() : null
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`

  try {
    return await fetch(buildUrl(path, options.query), {
      method: options.method ?? 'GET',
      headers,
      body: isFormData ? (options.body as FormData) : options.body === undefined ? undefined : JSON.stringify(options.body),
      // Needed so the browser sends/stores the httpOnly refresh cookie.
      credentials: 'include',
      signal: options.signal,
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw ApiError.networkFailure()
  }
}

function buildUrl(path: string, query?: Record<string, QueryValue>): string {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(query ?? {})) {
    if (Array.isArray(value)) value.forEach((item) => search.append(key, item))
    else if (value !== undefined && value !== null && value !== '') search.set(key, String(value))
  }
  const queryString = search.toString()
  return `${apiBaseUrl}${API_V1_PATH}${path}${queryString ? `?${queryString}` : ''}`
}
