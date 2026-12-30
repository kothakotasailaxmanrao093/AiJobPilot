import { afterEach, describe, expect, it, vi } from 'vitest'
import { jsonResponse } from '../../test/testUtils'
import { ApiError } from './apiError'
import { apiRequest, registerAuthHandlers } from './httpClient'

describe('apiRequest', () => {
  afterEach(() => registerAuthHandlers(null))

  it('sends the access token and returns the parsed body', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(200, { ok: true }))
    vi.stubGlobal('fetch', fetchMock)
    registerAuthHandlers({ getAccessToken: () => 'token-1', refreshAccessToken: vi.fn() })

    const body = await apiRequest<{ ok: boolean }>('/users/me', { query: { page: 2, search: '' } })

    expect(body).toEqual({ ok: true })
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(url).toBe('/api/v1/users/me?page=2')
    expect((init.headers as Record<string, string>).Authorization).toBe('Bearer token-1')
    expect(init.credentials).toBe('include')
  })

  it('refreshes once on 401 and retries with the new token', async () => {
    let token = 'expired'
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse(401, { error: { code: 'not_authenticated', message: 'expired' } }))
      .mockResolvedValueOnce(jsonResponse(200, { id: 'u1' }))
    vi.stubGlobal('fetch', fetchMock)
    const refreshAccessToken = vi.fn(async () => {
      token = 'fresh'
      return true
    })
    registerAuthHandlers({ getAccessToken: () => token, refreshAccessToken })

    const body = await apiRequest<{ id: string }>('/users/me')

    expect(body).toEqual({ id: 'u1' })
    expect(refreshAccessToken).toHaveBeenCalledTimes(1)
    const retryInit = fetchMock.mock.calls[1][1] as RequestInit
    expect((retryInit.headers as Record<string, string>).Authorization).toBe('Bearer fresh')
  })

  it('does not try to refresh for unauthenticated calls such as login', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(jsonResponse(401, { error: { code: 'invalid_credentials', message: 'Wrong' } })),
    )
    const refreshAccessToken = vi.fn()
    registerAuthHandlers({ getAccessToken: () => null, refreshAccessToken })

    await expect(apiRequest('/auth/login', { method: 'POST', body: {}, authenticated: false })).rejects.toThrow('Wrong')
    expect(refreshAccessToken).not.toHaveBeenCalled()
  })

  it('turns the error envelope into an ApiError with field errors', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        jsonResponse(422, {
          error: {
            code: 'validation_failed',
            message: 'Some fields are invalid.',
            correlation_id: 'req-123',
            details: [{ field: 'password', message: 'Too short' }],
          },
        }),
      ),
    )

    const error = await apiRequest('/auth/register', { method: 'POST', body: {} }).catch((caught: unknown) => caught)

    expect(error).toBeInstanceOf(ApiError)
    const apiError = error as ApiError
    expect(apiError.status).toBe(422)
    expect(apiError.correlationId).toBe('req-123')
    expect(apiError.messageForField('password')).toBe('Too short')
  })

  it('reports a network failure with a friendly message', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))

    await expect(apiRequest('/users/me')).rejects.toMatchObject({ code: 'network_error', status: 0 })
  })

  it('returns undefined for 204 No Content', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(null, { status: 204 })))

    await expect(apiRequest('/auth/logout', { method: 'POST' })).resolves.toBeUndefined()
  })

  it('sends FormData as multipart without forcing a JSON content type', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(201, { id: 'r1' }))
    vi.stubGlobal('fetch', fetchMock)
    const form = new FormData()
    form.append('file', new File(['%PDF-1.4'], 'cv.pdf', { type: 'application/pdf' }))

    await apiRequest('/resumes', { method: 'POST', body: form })

    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(init.body).toBe(form)
    expect((init.headers as Record<string, string>)['Content-Type']).toBeUndefined()
  })

  it('returns a Blob for downloads', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('file-bytes', { status: 200 })))

    const blob = await apiRequest<Blob>('/resumes/r1/file', { responseType: 'blob' })

    expect(await blob.text()).toBe('file-bytes')
  })
})
