/**
 * Runtime configuration read from Vite env variables (see .env.example).
 * The only place that touches import.meta.env.
 */

/** Empty string means "same origin": requests go to /api/... on this site. */
export const apiBaseUrl: string = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '')

export const API_V1_PATH = '/api/v1'
