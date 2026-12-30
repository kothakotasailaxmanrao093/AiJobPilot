# API Design

Base path: `/api/v1`. JSON only. Interactive docs at `/docs` when
`ENABLE_API_DOCS=true` (on by default locally, off in production).

## Conventions

* **Auth:** `Authorization: Bearer <access_token>`. The refresh token travels
  only as the httpOnly cookie `jp_refresh` (path `/api/v1/auth`).
* **Request bodies reject unknown fields** (`422`). Mass-assignment such as
  sending `"role"` is impossible.
* **Errors** always look like:
  ```json
  {"error": {"code": "validation_failed", "message": "Some fields are invalid.",
             "correlation_id": "6f1c…", "details": [{"field": "password", "message": "…"}]}}
  ```
  Codes: `validation_failed` 422 · `not_authenticated` / `invalid_credentials` 401 ·
  `permission_denied` / `account_suspended` 403 · `not_found` 404 · `conflict` 409 ·
  `payload_too_large` 413 · `rate_limited` 429 (with `Retry-After`) · `internal_error` 500.
* **Correlation id:** every response has `X-Request-ID`. Clients may send one
  (8–64 safe characters); otherwise the server generates it.
* **Pagination:** `?page=1&page_size=20` (max 100) returns `{items, total, page, page_size}`.
* **Timestamps:** ISO-8601 UTC.
* **Naming:** plural nouns for collections, `snake_case` JSON fields, verbs only
  for actions that are not CRUD (`/suspend`, `/reactivate`).

## Endpoints (implemented)

### Health
| Method | Path | Auth | Result |
|---|---|---|---|
| GET | `/health/live` | — | `{"status":"ok"}` |
| GET | `/health/ready` | — | 200 when MongoDB answers, 503 otherwise |

### Auth
| Method | Path | Auth | Body → Result |
|---|---|---|---|
| POST | `/auth/invitations/lookup` | — | `{token}` → `{email, expires_at}`; 422 if invalid, expired, used or revoked |
| POST | `/auth/register` | — | `{invitation_token, password, full_name, timezone?}` → 201 `AuthResponse` + cookie. The email comes from the invitation; sending `email` or `role` is a 422 |
| POST | `/auth/login` | — | `{email, password}` → `AuthResponse` + cookie |
| POST | `/auth/refresh` | cookie | → `AuthResponse` + rotated cookie |
| POST | `/auth/logout` | cookie | → 204, cookie cleared, session family revoked |
| POST | `/auth/forgot-password` | — | `{email}` → 202 (identical whether or not the email exists) |
| POST | `/auth/reset-password` | — | `{token, new_password}` → 200; all sessions revoked |
| POST | `/auth/change-password` | bearer | `{current_password, new_password}` → 204; other sessions revoked |

`AuthResponse = {access_token, token_type: "bearer", expires_at, user: UserResponse}`
`UserResponse = {id, email, full_name, role, status, timezone, created_at, last_login_at}`

Rate limits (per IP / per email): login 20/min and 10 per 15 min; registration
10/hour; invitation lookup 30/hour; password reset 10/hour and 3/hour.

JobPilot is **invite-only**: there is no way to create an account without an
invitation from a super admin. The invite token travels in request bodies,
never in API URLs, so it stays out of access logs.

### Current user
| Method | Path | Auth | Result |
|---|---|---|---|
| GET | `/users/me` | bearer | `UserResponse` |
| PATCH | `/users/me` | bearer | `{full_name?, timezone?}` → `UserResponse` |
| GET | `/users/me/export` | bearer | ZIP: `jobpilot-data.json` (account, profile, experiences, preferences, resumes, applications and their events, notifications, automation settings, matches, the audit entries about you; no password or token hashes) + `resumes/` files. 5 per hour. Audited `DATA_EXPORTED` |
| POST | `/users/me/delete` | bearer | `{password}` → 204 and the refresh cookie cleared. Deletes the user and everything they own, resume files included; audit entries are kept with a one-way pseudonym. 422 on a wrong password (not 401, so the client does not refresh and retry); 409 for the only super admin. 5 per 15 minutes |

There is deliberately no `/users/{id}` for regular users.

### Admin (SUPER_ADMIN only; enforced for the whole router)
| Method | Path | Result |
|---|---|---|
| GET | `/admin/users?search=&role=&status=&page=&page_size=` | `Page[UserResponse]` |
| GET | `/admin/users/{id}` | `UserResponse` (malformed id → 404) |
| POST | `/admin/users/{id}/suspend` | `{reason}` → `UserResponse`; sessions revoked; audited |
| POST | `/admin/users/{id}/reactivate` | `UserResponse`; audited |
| GET | `/admin/audit-logs?action=&actor_id=&page=&page_size=` | `Page[AuditLogEntry]` |
| POST | `/admin/invitations` | `{email}` → 201 `InvitationResponse` + `invite_link` (shown once). Emails the link best-effort (`email_sent`); re-inviting revokes the earlier link; 409 if the account exists; audited |
| GET | `/admin/invitations?page=&page_size=` | `Page[InvitationResponse]`, newest first |
| POST | `/admin/invitations/{id}/revoke` | `InvitationResponse`; 409 unless pending; audited |

`InvitationResponse = {id, email, status: PENDING|ACCEPTED|REVOKED|EXPIRED, email_sent, created_at, expires_at, accepted_at}`

Guards: an admin cannot suspend themselves, and the last active super admin
cannot be suspended.

### Profile (bearer; always the caller's own data)
| Method | Path | Result |
|---|---|---|
| GET | `/profile` | `ProfileResponse` (empty profile if none saved) |
| PUT | `/profile` | Full replace of editable fields → `ProfileResponse`. Changed fields get `source: USER`; unchanged keep their provenance; cleared fields lose it |
| GET | `/profile/onboarding-status` | `{has_profile_basics, experience_count, resume_count, has_preferences}` |
| GET | `/profile/experiences` | `ExperienceResponse[]`, newest start first |
| POST | `/profile/experiences` | `{title, company, location?, start_month, end_month?, description?}` → 201 |
| PUT | `/profile/experiences/{id}` | same body → `ExperienceResponse` |
| DELETE | `/profile/experiences/{id}` | 204 |

`ProfileResponse = {headline, phone, location, linkedin_url, github_url, portfolio_url, summary, skills[], years_of_experience, work_authorization, field_sources: {field: {source, resume_id, verified_at}}, updated_at}`

### Resumes (bearer; owner only)
| Method | Path | Result |
|---|---|---|
| GET | `/resumes` | `ResumeResponse[]`, newest first (no text) |
| POST | `/resumes` | multipart field `file` (PDF/DOCX, ≤5 MB, ≤10 per user) → 201 `ResumeDetailResponse`; 422 with `details[0].field = "file"` if rejected; 409 at the cap; 413 if the body is too large |
| GET | `/resumes/{id}` | `ResumeDetailResponse` (suggestions, first 3000 characters of text) |
| GET | `/resumes/{id}/file` | the file, as an attachment |
| POST | `/resumes/{id}/default` | `ResumeResponse`; the only default from now on |
| POST | `/resumes/{id}/suggestions/apply` | `{fields: ["phone" \| "linkedin_url" \| "github_url" \| "portfolio_url" \| "skills"]}` → `ProfileResponse`. Values come from the stored extraction, never the request. Skills are merged |
| DELETE | `/resumes/{id}` | 204; file deleted; newest remaining becomes default |

`ResumeResponse = {id, filename, kind: PDF|DOCX, size_bytes, status: PARSED|PARSE_FAILED, parse_error, page_count, is_default, created_at}`

### Preferences (bearer)
| Method | Path | Result |
|---|---|---|
| GET | `/preferences` | `PreferencesResponse` (defaults with `updated_at: null` if never saved) |
| PUT | `/preferences` | `{desired_titles[], locations[], workplace: REMOTE_ONLY\|HYBRID_OR_REMOTE\|ANY, employment_types[≥1], minimum_salary?, salary_currency? (required with salary), excluded_companies[]}` |

Another user's ids always give 404, never 403, so ids cannot be probed.

### Jobs (bearer; shared catalogue, read-only)
| Method | Path | Result |
|---|---|---|
| GET | `/jobs` | `Page[JobSummaryResponse]`, newest first. Query: `q` (title, company, department), `location`, `workplace` (REMOTE\|HYBRID\|ONSITE), `employment_type` (FULL_TIME\|PART_TIME\|CONTRACT\|INTERNSHIP), `posted_within_days` (1–365), `hide_excluded_companies` (default `true`, uses the caller's preferences), `added_by_me` (only jobs the caller added by link), `page`, `page_size`. Closed jobs and cross-board duplicates are not listed. Includes the caller's own jobs added by link, never anyone else's. Each item has `provider` (null for a job added by link) and `added_by_you` |
| GET | `/jobs/{id}` | `JobDetailResponse` (adds plain-text `description`, `apply_url`, `is_active`, `first_seen_at`, `last_seen_at`, `closed_at`). Closed jobs still open by id; another user's job added by link is 404 |
| POST | `/jobs/manual` | "Add a job by link": `{url (http/https only), title, company_name, location?, workplace? (default UNKNOWN), employment_type?, description? (≤15,000)}` → 201 `JobDetailResponse`. The link is stored, never fetched. Only the caller sees the job; it is matched and can be prepared like any other. 409 if the caller already added that link or has 200 such jobs; unknown fields 422 |
| DELETE | `/jobs/{id}` | 204: removes a job the caller added by link (applications keep their copy of title, company and link). 404 for board jobs and other users' jobs |

`JobSummaryResponse = {id, title, company_name, location, workplace, employment_type, department, salary {minimum, maximum, currency, interval} | null, posted_at, provider}`

### Matches (bearer; always the caller's own)
| Method | Path | Result |
|---|---|---|
| GET | `/matches` | `MatchPageResponse`: `items[] = {job: JobSummaryResponse, score, eligible, factors[], checks[], matched_skills[], missing_skills[]}`, best first, plus `computed_at`, `is_updating`, `missing_inputs[]` (DESIRED_TITLES \| SKILLS \| EXPERIENCE \| LOCATIONS). Query: `min_score` (0–100), `include_ineligible` (default `false`), `page`, `page_size`. Recalculates first if the inputs changed |
| GET | `/jobs/{id}/match` | `JobMatchResponse`: the same explanation for one job, calculated live (works for closed jobs) plus `missing_inputs`; 404 for unknown ids |

`factors[] = {key: ROLE|SKILLS|EXPERIENCE|LOCATION, label, weight, score 0..1, status: MATCH|PARTIAL|MISS|UNKNOWN, reason}`;
`checks[] = {key: OPEN|COMPANY|WORKPLACE|EMPLOYMENT_TYPE|LOCATION|SALARY, label, status: PASS|FAIL|UNKNOWN, reason}`.

### Admin job sources (SUPER_ADMIN)
| Method | Path | Result |
|---|---|---|
| GET | `/admin/job-sources/suggestions` | `SuggestedBoardResponse[] {provider, board_token, company_name, group (INDIA\|AI\|GLOBAL), board_url}`: the starter list of 152 companies with working public boards (`app/modules/jobs/suggestions.py`), minus boards already added |
| POST | `/admin/job-sources/suggestions/add-all` | 202 `{status: "started"\|"nothing_to_add", count}`. Adds every company still on the starter list in the background, one at a time with a 1 s pause; stops early when the database reaches 80% of `DATABASE_STORAGE_LIMIT_MB`. The admin gets a notification (kind `JOB_SOURCES`) with the result. 409 if a run is already going |
| GET | `/admin/job-sources/feeds` | `JobFeedResponse[] {provider: HIMALAYAS\|JOBICY\|ADZUNA, name, country, configured, source_id}`: job feeds, whether they can be turned on (Adzuna: key set; the others always) and whether they are on. Turning one on is `POST /admin/job-sources` with `board_token = country` (`india` for Himalayas and Jobicy) |
| GET | `/admin/job-sources` | `JobSourceResponse[]` with `health` (NEVER_SYNCED\|HEALTHY\|FAILING\|DISABLED), `sync` state and `board_url` |
| POST | `/admin/job-sources` | `{provider (GREENHOUSE\|LEVER\|ASHBY\|WORKABLE\|SMARTRECRUITERS\|RECRUITEE\|ADZUNA\|HIMALAYAS\|JOBICY), board_token, company_name}` → 201 `SyncResultResponse` after a first sync; 422 on `board_token` if the board does not exist (nothing saved); 422 on `provider` for ADZUNA when its keys are not set; 409 if already added. For ADZUNA, `board_token` is a country code (`in`, `gb`, `us`, …) and the searches come from users' desired titles and places |
| PATCH | `/admin/job-sources/{id}` | `{company_name?, is_enabled?}` → `JobSourceResponse` |
| DELETE | `/admin/job-sources/{id}` | 204; the board's jobs are deleted too |
| POST | `/admin/job-sources/{id}/sync` | `SyncResultResponse {source, succeeded, added, closed, seen, error}`; 409 if a sync is already running |
| POST | `/admin/job-sources/sync-all` | 202; every enabled board, one at a time, in the background |

All job-source changes and syncs are written to the audit log.

### Applications (bearer; always the caller's own)
JobPilot never submits an application. It prepares a packet; the user applies
on the company's own site and records that they did.

| Method | Path | Result |
|---|---|---|
| POST | `/applications` | `{job_id}` → 201 `{application, warnings[]}` (warnings: preference checks the job fails). 409 if one exists for the job; 422 if the job has closed |
| POST | `/applications/prepare-matches` | `{min_score (50–100, default 75), limit (1–50, default 20)}` → `{prepared: ApplicationSummary[], already_prepared, failed}`. Prepares a draft (PREPARED) for each eligible match at or above the score that has no application yet. Drafts only: nothing is approved or sent. Used by the **Apply queue** page |
| GET | `/applications` | `Page[ApplicationSummary]`; `status` (repeatable), `job_id`, `page`, `page_size` |
| GET | `/applications/{id}` | `Application`: job snapshot, resume, cover letter, answers, notes, status, `allowed_next[]` |
| PATCH | `/applications/{id}` | `{cover_letter?, notes?, resume_id?, clear_resume?}`; editing an approved packet returns it to PREPARED; packet changes after applying → 422 |
| POST | `/applications/{id}/approve` | PREPARED → APPROVED |
| POST | `/applications/{id}/submitted` | APPROVED → SUBMITTED (the user says they applied) |
| POST | `/applications/{id}/outcome` | `{status: INTERVIEWING\|OFFER\|REJECTED, note?}` |
| POST | `/applications/{id}/withdraw` | any open status → WITHDRAWN |
| GET | `/applications/{id}/events` | timeline, oldest first |

Status moves outside `allowed_next` return 422.

### Dashboard and notifications (bearer)
| Method | Path | Result |
|---|---|---|
| GET | `/dashboard/summary` | `applications_by_status`, `applications_to_do`, `applied_total`, `applied_last_30_days`, `response_rate` (null until something is applied for), `submitted_per_week[8]`, `eligible_matches`, `strong_matches`, `strong_score`, `best_match_score`, `listed_jobs` |
| GET | `/notifications` | `Page[Notification]`, newest first; `unread_only` |
| GET | `/notifications/unread-count` | `{unread}` |
| POST | `/notifications/{id}/read` | 204; 404 for someone else's |
| POST | `/notifications/read-all` | `{unread: 0}` |

### Automation (bearer)
| Method | Path | Result |
|---|---|---|
| GET | `/automation/settings` | `{enabled, min_score, daily_limit, min_score_floor, daily_limit_cap, updated_at}`; off by default |
| PUT | `/automation/settings` | `{enabled, min_score 50–100, daily_limit 1–50}`; audited `AUTOMATION_SETTINGS_CHANGED` |

### Scheduled tasks (no user; secret header)
| Method | Path | Result |
|---|---|---|
| POST | `/internal/cron` | Header `X-Cron-Secret`. Runs the daily tasks and returns `{tasks: [{task, user_id, outcome: ran\|skipped\|failed, count, detail}]}`. 404 when `CRON_SECRET` is unset or the header is missing or wrong (constant-time comparison). Not in the OpenAPI schema |

### Admin system status (SUPER_ADMIN)
| Method | Path | Result |
|---|---|---|
| GET | `/admin/system/status` | `{cron_configured, job_sources_by_health, last_job_sync_at, listed_jobs, latest_runs[], failed_runs_last_7_days}` |
| GET | `/admin/automation-runs` | `Page[AutomationRun]`, newest first, with `user_email` for per-user runs |

Every user-scoped route derives `user_id` from the token. A client-supplied
`user_id` is never trusted.
