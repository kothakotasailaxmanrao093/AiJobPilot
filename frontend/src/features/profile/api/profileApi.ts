/** Calls to /api/v1/profile/*. Always the signed-in user's own data. */
import { apiRequest } from '../../../lib/api/httpClient'
import type { Experience, ExperienceInput, OnboardingStatus, Profile, ProfileFields } from '../types'

export const profileApi = {
  getProfile: (signal?: AbortSignal) => apiRequest<Profile>('/profile', { signal }),

  updateProfile: (fields: ProfileFields) => apiRequest<Profile>('/profile', { method: 'PUT', body: fields }),

  getOnboardingStatus: (signal?: AbortSignal) =>
    apiRequest<OnboardingStatus>('/profile/onboarding-status', { signal }),

  listExperiences: (signal?: AbortSignal) => apiRequest<Experience[]>('/profile/experiences', { signal }),

  addExperience: (input: ExperienceInput) =>
    apiRequest<Experience>('/profile/experiences', { method: 'POST', body: input }),

  updateExperience: (experienceId: string, input: ExperienceInput) =>
    apiRequest<Experience>(`/profile/experiences/${encodeURIComponent(experienceId)}`, {
      method: 'PUT',
      body: input,
    }),

  deleteExperience: (experienceId: string) =>
    apiRequest<void>(`/profile/experiences/${encodeURIComponent(experienceId)}`, { method: 'DELETE' }),
}
