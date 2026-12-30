/** Calls to /api/v1/resumes/*. Always the signed-in user's own files. */
import { apiRequest } from '../../../lib/api/httpClient'
import type { Profile } from '../../profile/types'
import type { Resume, ResumeDetail, SuggestionField } from '../types'

/** Mirrors the backend limits, so the browser can stop an oversized file before uploading it. */
export const RESUME_MAX_BYTES = 5 * 1024 * 1024
export const RESUME_MAX_COUNT = 10
export const RESUME_ACCEPT = '.pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document'

export const resumesApi = {
  listResumes: (signal?: AbortSignal) => apiRequest<Resume[]>('/resumes', { signal }),

  getResume: (resumeId: string, signal?: AbortSignal) =>
    apiRequest<ResumeDetail>(`/resumes/${encodeURIComponent(resumeId)}`, { signal }),

  uploadResume: (file: File) => {
    const form = new FormData()
    form.append('file', file)
    return apiRequest<ResumeDetail>('/resumes', { method: 'POST', body: form })
  },

  downloadResume: (resumeId: string) =>
    apiRequest<Blob>(`/resumes/${encodeURIComponent(resumeId)}/file`, { responseType: 'blob' }),

  makeDefault: (resumeId: string) =>
    apiRequest<Resume>(`/resumes/${encodeURIComponent(resumeId)}/default`, { method: 'POST' }),

  applySuggestions: (resumeId: string, fields: SuggestionField[]) =>
    apiRequest<Profile>(`/resumes/${encodeURIComponent(resumeId)}/suggestions/apply`, {
      method: 'POST',
      body: { fields },
    }),

  deleteResume: (resumeId: string) =>
    apiRequest<void>(`/resumes/${encodeURIComponent(resumeId)}`, { method: 'DELETE' }),
}
