/** A field-level validation problem reported by the API. */
export interface FieldError {
  field: string
  message: string
}

/** Shape of every error body the backend returns. */
interface ErrorEnvelope {
  error?: {
    code?: string
    message?: string
    correlation_id?: string | null
    details?: unknown
  }
}

const NETWORK_ERROR_MESSAGE = 'Could not reach JobPilot. Check your connection and try again.'

/** Any failed API call. UI code shows `message` and, per field, `fieldErrors`. */
export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly correlationId: string | null
  readonly fieldErrors: FieldError[]

  constructor(options: {
    status: number
    code: string
    message: string
    correlationId?: string | null
    fieldErrors?: FieldError[]
  }) {
    super(options.message)
    this.name = 'ApiError'
    this.status = options.status
    this.code = options.code
    this.correlationId = options.correlationId ?? null
    this.fieldErrors = options.fieldErrors ?? []
  }

  /** Message for one form field, if the API flagged it. */
  messageForField(field: string): string | undefined {
    return this.fieldErrors.find((fieldError) => fieldError.field === field)?.message
  }

  static networkFailure(): ApiError {
    return new ApiError({ status: 0, code: 'network_error', message: NETWORK_ERROR_MESSAGE })
  }

  static async fromResponse(response: Response): Promise<ApiError> {
    let envelope: ErrorEnvelope = {}
    try {
      envelope = (await response.json()) as ErrorEnvelope
    } catch {
      // Not JSON (e.g. a proxy error page); fall through to a generic message.
    }
    const error = envelope.error ?? {}
    return new ApiError({
      status: response.status,
      code: error.code ?? 'http_error',
      message: error.message ?? `Request failed (${response.status}).`,
      correlationId: error.correlation_id ?? response.headers.get('X-Request-ID'),
      fieldErrors: Array.isArray(error.details) ? (error.details as FieldError[]) : [],
    })
  }
}

/** Best human-readable message for anything thrown. */
export function describeError(error: unknown): string {
  if (error instanceof ApiError) return error.message
  return 'Something unexpected happened. Please try again.'
}
