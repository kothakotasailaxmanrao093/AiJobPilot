export type ResumeKind = 'PDF' | 'DOCX'

/** Mirrors backend `ResumeStatus`. */
export type ResumeStatus = 'PARSED' | 'PARSE_FAILED'

/** Mirrors backend `ResumeResponse`. */
export interface Resume {
  id: string
  filename: string
  kind: ResumeKind
  size_bytes: number
  status: ResumeStatus
  parse_error: string | null
  page_count: number | null
  is_default: boolean
  created_at: string
}

/** Mirrors backend `ResumeSuggestions`: found in the file, not yet confirmed. */
export interface ResumeSuggestions {
  phone: string | null
  linkedin_url: string | null
  github_url: string | null
  portfolio_url: string | null
  skills: string[]
}

export type SuggestionField = keyof ResumeSuggestions

/** Mirrors backend `ResumeDetailResponse`. */
export interface ResumeDetail extends Resume {
  suggestions: ResumeSuggestions
  text_preview: string
  text_length: number
}
