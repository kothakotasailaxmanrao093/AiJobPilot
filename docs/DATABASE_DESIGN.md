# Database Design (MongoDB Atlas)

Conventions: `snake_case` field names; plural collection names; every
timestamp is timezone-aware UTC (`tz_aware=True`); ids are ObjectIds, exposed to
clients as strings named `id`. Collection names live in `backend/app/db/collections.py`,
indexes in `backend/app/db/indexes.py`.

## Implemented (Phase 1)

### `users`
| Field | Type | Notes |
|---|---|---|
| `_id` | ObjectId | |
| `email` | string | lower-cased; **unique** |
| `full_name` | string | 1–120 chars |
| `password_hash` | string | Argon2id; never returned by the API |
| `role` | `USER` \| `SUPER_ADMIN` | public registration can only create `USER` |
| `status` | `ACTIVE` \| `SUSPENDED` | checked on every request |
| `timezone` | IANA name | drives daily automation (Phase 7) |
| `created_at`, `updated_at`, `last_login_at`, `password_changed_at` | datetime | |

Indexes: `uniq_email` (unique), `role_status`, `created_at_desc`.

### `refresh_sessions`
| Field | Notes |
|---|---|
| `user_id`, `family_id` | the family is one login's rotation chain |
| `token_hash` | SHA-256 of the cookie value; **unique** |
| `expires_at` | **TTL index**: MongoDB deletes expired sessions |
| `revoked_at`, `revoked_reason` | `ROTATED`, `LOGOUT`, `REUSE_DETECTED`, `PASSWORD_CHANGED`, `ACCOUNT_SUSPENDED` |
| `ip_address`, `user_agent`, `created_at` | |

### `password_reset_tokens`
`user_id`, `token_hash` (unique), `expires_at` (TTL), `used_at`, `created_at`.
Requesting a new link deletes the user's earlier unused tokens.

### `invitations`
`email`, `invited_by`, `token_hash` (SHA-256 of a 256-bit token; the raw token
is never stored), `created_at`, `expires_at` (default 7 days,
`INVITATION_TTL_DAYS`), `accepted_at`, `accepted_user_id`, `revoked_at`,
`email_sent`. Status is derived from the timestamps, never stored.
Indexes: `uniq_token_hash`, `email_created`, `created_at_desc`. Records are kept
(not TTL-deleted) so the admin can see who accepted.

### `audit_logs` (append-only)
`action`, `actor_id`, `target_type`, `target_id`, `metadata` (never secrets),
`ip_address`, `user_agent`, `correlation_id`, `created_at`.
Indexes: `created_at_desc`, `actor_created`, `target_created`, `action_created`.

### `resume_files.files` / `resume_files.chunks` (GridFS bucket)
Resume file bytes, split into 255 KB chunks by GridFS. File records carry
`metadata.owner_user_id` and `metadata.content_type`; index `owner_user_id`.
Every read and delete filters on the owner (`GridFsResumeFileStorage`).
Storage budget: the Atlas M0 cluster holds 512 MB for *everything*, so uploads
are capped (5 MB per file, 10 files per user). With the expected ~5 users that is
well under 100 MB, and `check_connections` warns at 80% regardless.

### `profiles` (one per user)
`user_id`, `headline`, `phone`, `location`, `linkedin_url`, `github_url`,
`portfolio_url`, `summary`, `skills[]`, `years_of_experience`,
`work_authorization`, `field_sources.{field}: {source, resume_id, verified_at}`,
`created_at`, `updated_at`. Index: `uniq_user_id`.

### `experiences`
`user_id`, `title`, `company`, `location`, `start_month` / `end_month`
(`"YYYY-MM"` strings, which sort correctly; null end = current), `description`,
`source`, `verified_at`, `created_at`, `updated_at`. Index: `user_start`.

### `resumes`
`user_id`, `file_id` (GridFS id), `filename` (cleaned), `content_type`
(from the detected type, not the browser), `kind`, `size_bytes`, `status`,
`parse_error`, `page_count`, `text` (≤100k characters; never in list
responses), `suggestions` (`phone`, `linkedin_url`, `github_url`,
`portfolio_url`, `skills[]`), `is_default`, `created_at`.
Indexes: `user_created`, `uniq_file_id`.

### `application_preferences` (one per user)
`user_id`, `desired_titles[]`, `locations[]`, `workplace`,
`employment_types[]`, `minimum_salary`, `salary_currency`,
`excluded_companies[]`, `created_at`, `updated_at`. Index: `uniq_user_id`.

### `job_sources` (platform-wide, admin managed)
`provider` (GREENHOUSE | LEVER | ASHBY | WORKABLE | SMARTRECRUITERS |
RECRUITEE), `board_token`, `company_name`, `is_enabled`,
`sync {status: IDLE|RUNNING, last_started_at, last_finished_at,
last_success_at, last_error, consecutive_failures, jobs_active,
jobs_added_last_run, jobs_closed_last_run}`, `created_by`, `created_at`,
`updated_at`. Index: `uniq_provider_board` on `{provider, board_token}`.
`sync.status = RUNNING` is the sync lock (taken with one atomic update).

### `jobs` (board jobs shared by every user; jobs added by link private)
`source_id`, `provider`, `owner_user_id`, `external_id`, `title`, `company_name`, `location`,
`workplace`, `employment_type`, `department`, `salary {minimum, maximum,
currency, interval}`, `description` (plain text, ≤15,000 chars), `apply_url`,
`posted_at`, `source_updated_at`, `is_active`, `closed_at`, `duplicate_of`,
`first_seen_at`, `last_seen_at`, plus internal fields `dedupe_fingerprint`
(sha256 of normalised company + title + location), `company_key` and
`search_text`.
Jobs from a feed (Adzuna, Himalayas, Jobicy) keep each job's own
`company_name`, and are closed only after 14 days without appearing (a search
returns a sample, and Jobicy lists only the last 7 days); board jobs close as
soon as the board drops them. `expires_at` (feeds that publish an end date)
closes a job at the first sync after that date, seen or not.
Indexes: `uniq_source_external_id` `{source_id, external_id}` (unique);
`listing` `{is_active, duplicate_of, posted_at desc}`; `dedupe_fingerprint`;
`source_active` `{source_id, is_active}`; `closed_at`; `owner_url`
`{owner_user_id, apply_url}`.
**Jobs added by link** ("Add a job by link", `POST /jobs/manual`) live here
too, with `owner_user_id` set, `provider: null`, `source_id:
"manual:<user id>"` and a random `external_id`. Board jobs have
`owner_user_id: null` (or no field, for jobs synced before this existed).
Every user-facing read (`search`, `find`, `find_many`, `listed_for_matching`)
filters `owner_user_id ∈ {null, viewer}`, so another user's private job is a
404. Board syncs never close, deduplicate against or delete them; the shared
counts (`count_listed`) leave them out. At most 200 per user; the same link
twice is refused.
Matching fields, read from the posting at sync time: `skills[]`,
`min_years_experience`, `signals_version` (older versions are re-read
automatically).
Closed jobs are deleted 30 days after closing, and a board is capped at 1,000
jobs, which keeps this collection small on the 512 MB free cluster.

### `job_matches` (per user)
`user_id`, `job_id`, `score` (0–100), `eligible`, `factors[]`, `checks[]`,
`matched_skills[]`, `missing_skills[]`, `posted_at`, `computed_at`.
Indexes: `uniq_user_job` `{user_id, job_id}` (unique); `user_ranking`
`{user_id, eligible, score desc, posted_at desc}`; `user_computed_at`.
Only each user's best 500 are kept; a recalculation replaces them.

### `match_runs` (one per user)
`user_id`, `status` (IDLE | RUNNING: the recalculation lock, expires after
2 minutes), `started_at`, `inputs_fingerprint` (hash of everything matching
reads from the user, plus rule versions), `catalogue_version` (listed job
count + latest sync time + the user's own added-job count and newest id),
`computed_at`, `jobs_scored`, `matches_stored`.
Index: `uniq_user_id`.

### `applications` (per user)
`user_id`, `job_id`, `status` (PREPARED → APPROVED → SUBMITTED →
INTERVIEWING/OFFER/REJECTED, or WITHDRAWN), `origin` (USER | AUTOMATION),
`job` (snapshot: title, company, location, apply URL), `match_score`,
`resume_id`, `cover_letter`, `answers[] {key, label, value|null}`, `notes`,
`created_at`, `updated_at`, `status_changed_at`, `approved_at`,
`submitted_at`, `closed_at`, `follow_up_reminded_at`.
Indexes: **`uniq_user_job` `{user_id, job_id}` unique** (one application per
job, whoever prepares it); `user_status_updated`; `user_submitted`;
`status_changed` (for follow-up reminders). Status changes use an atomic
"update if status is still X", so two tabs cannot both move it.

### `application_events` (per user, append-only)
`user_id`, `application_id`, `status`, `note`, `created_at`.
Index: `user_application_created`.

### `notifications` (per user)
`user_id`, `kind` (NEW_MATCHES | FOLLOW_UP | AUTOMATION | JOB_SOURCES), `title`, `body`,
`link` (an in-app path), `created_at`, `read_at`, `dedupe_key`.
Indexes: `user_read_created`; `uniq_dedupe_key` (unique, sparse: the same
reminder is never sent twice).

### `automation_settings` (one per user)
`user_id`, `enabled` (default false), `min_score`, `daily_limit`, `updated_at`.
Index: `uniq_user_id`.

### `automation_runs`
`run_type` (JOB_SYNC | MATCH_REFRESH | AUTO_PREPARE | FOLLOW_UPS), `user_id`
(null for platform-wide runs), `local_date` (the user's calendar date, UTC for
platform runs), `status` (RUNNING | SUCCEEDED | FAILED), `started_at`,
`finished_at`, `count`, `detail`.
Indexes: **`uniq_user_type_date` `{user_id, run_type, local_date}` unique**
(each task runs at most once a day, even if two schedulers fire together);
`started_at_desc`.

### Account deletion
`POST /users/me/delete` removes, for that `user_id`: profiles, experiences,
application_preferences, resumes and their GridFS files, applications,
application_events, notifications, automation_settings, automation_runs,
job_matches, match_runs, refresh_sessions, password_reset_tokens, the jobs
they added by link (`jobs` with their `owner_user_id`), plus invitations sent
to the email address. `audit_logs` entries stay, with the
user id replaced by a one-way pseudonym and the IP and user agent of their own
actions removed. The list lives in `app/modules/privacy/service.py`
(`USER_COLLECTIONS`); a test fails if a collection holds a user's documents and
is missing from it.

**Ownership rule:** every repository method for a user-owned collection takes
`user_id` as a required argument and includes it in the filter. There is no
`find_by_id(id)` without `user_id` for user-owned data. This makes IDOR a
compile-time-visible mistake rather than a runtime surprise.

**Duplicate-application safety:** the unique `{user_id, job_id}` index on
`applications` means that even a user and the daily automation preparing the
same job at the same moment cannot create two applications.

## Schema evolution

1. **Additive changes** (new optional field, new collection, new index) need no
   migration: code tolerates the field being absent; indexes are created at
   startup by `create_indexes`.
2. **Changing an index** (options or keys): give it a new name, deploy (both
   exist), then drop the old one in a follow-up release.
3. **Backfills / renames:** a numbered script in `backend/app/migrations/`
   (created when first needed), recorded in a `schema_migrations` collection,
   idempotent, run as a one-off Render job *before* deploying code that depends
   on it.
4. **Destructive migrations** (dropping fields or data) need explicit
   approval, and a backup snapshot taken in Atlas first.
