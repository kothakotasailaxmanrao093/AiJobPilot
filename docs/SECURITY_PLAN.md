# Security Plan

## Implemented controls (Phase 1), each with the test that proves it

| Threat | Control | Test |
|---|---|---|
| Privilege escalation at sign-up | No `role` field; unknown fields rejected | `test_registration_cannot_choose_a_role` |
| Strangers creating accounts | Invite-only: registration needs a pending invitation (256-bit, hashed, single-use, 7-day expiry, revocable); the email is taken from the invitation | `tests/integration/test_invitations.py`, `test_registration_cannot_choose_an_email` |
| Escalation via profile update | `PATCH /users/me` allow-list | `test_user_cannot_promote_themselves_through_profile_update` |
| Stale role in token | Role and status re-read from the DB on every request | `test_role_in_token_is_not_trusted_after_demotion` |
| Non-admin reaches admin API | Router-level `require_super_admin` | `test_regular_user_is_forbidden_from_every_admin_endpoint` (all routes) |
| IDOR on accounts | No user-id routes for users; `/me` only | `test_users_only_ever_see_their_own_account` |
| Password theft from DB | Argon2id; hashes never serialized | `test_register_returns_session_and_never_exposes_password_hash` |
| User enumeration | Same error for wrong password and unknown email; dummy hash to equalize timing; forgot-password always 202 | `test_wrong_password_and_unknown_email_get_identical_errors`, `test_unknown_and_known_emails_get_the_same_response` |
| Brute force | Per-IP and per-email limits | `test_login_is_rate_limited_per_email` |
| JWT forgery | Algorithm pinned; `iss`/`aud`/`type`/`exp` required | `test_unsigned_alg_none_token_is_rejected`, `test_tampered_payload_is_rejected` and others |
| Refresh token theft | httpOnly cookie, hashed storage, rotation, family revocation on reuse | `test_replaying_a_rotated_refresh_token_revokes_the_whole_session` |
| Session persistence after compromise | Password reset/change revokes sessions; suspension revokes sessions | `test_reset_changes_password_and_signs_out_existing_sessions`, `test_change_password_keeps_this_device_and_signs_out_others` |
| Reset link abuse | 256-bit, hashed, single-use, 30 min TTL; new link invalidates old | `test_reset_token_works_only_once`, `test_requesting_a_new_link_invalidates_the_previous_one` |
| NoSQL / regex injection | Pydantic types; admin search is `re.escape`d | `test_search_input_is_matched_literally_not_as_regex` |
| Oversized payloads | Body size middleware (declared and streamed) | `test_oversized_body_is_rejected` |
| Leaking internals | Generic 500 with correlation id; validation errors never echo values | `test_validation_errors_never_echo_submitted_values` |
| Header-based attacks | `nosniff`, `X-Frame-Options: DENY`, CSP `default-src 'none'`, HSTS in prod | `test_every_response_carries_a_correlation_id_and_security_headers` |
| Cross-origin abuse | Explicit CORS allow-list; production refuses `*` | `test_cors_allows_configured_origin_only`, settings tests |
| Insecure production config | Boot fails without a strong `JWT_SECRET_KEY`, Secure cookie and explicit CORS | `tests/unit/test_settings.py` |
| IP spoofing for rate limits | `TRUSTED_PROXY_HOPS`: forged left-most `X-Forwarded-For` entries are ignored | `tests/unit/test_client_ip.py` |
| Lost admin access | Last active super admin cannot be suspended; super admins only created by CLI | `test_admin_cannot_suspend_themselves`, CLI tests |
| IDOR on profile data and resumes | Every repository method filters on `user_id` from the token; other users' ids give 404 | `tests/integration/test_cross_user_access.py` (checked by mutation: removing the filter fails it) |
| Spoofed or dangerous uploads | Type from magic bytes, extension must agree; only PDF/DOCX; DOCX zip-bomb limits; encrypted files refused; filename cleaned | `tests/unit/test_resume_files.py`, `test_spoofed_and_unreadable_files` |
| Oversized uploads | 5 MB + framing at the transport layer for the upload path only; checked again in the service | `test_oversized_upload_is_rejected` |
| Serving a malicious file back | Downloads are owner-only attachments with `nosniff`, `no-store` and CSP `default-src 'none'`; the server never renders files | `test_docx_upload_and_download_round_trip` |
| Parser hang or exhaustion | Parsing in a worker thread with a 20 s timeout, 30 pages, 100k characters | `tests/unit/test_resume_files.py` |
| Job board fetch abused for SSRF | Only two fixed API hosts; the board name must match `^[a-z0-9][a-z0-9._-]{0,99}$` (no slashes, `?`, `#` or `@`, and never `.` or `..`, so it stays one path segment); redirects are not followed; 30 s timeout | `tests/unit/test_job_boards.py` |
| Huge or hostile job board responses | Streaming read capped at 25 MB, at most 1,000 jobs per board, descriptions cut to 15,000 characters | `tests/unit/test_job_boards.py`, `tests/integration/test_jobs.py` |
| Script in job descriptions | HTML is converted to plain text on the server (scripts and styles dropped) and the UI renders it as text, never as markup; apply links must be http(s) and open with `noopener noreferrer` | `tests/unit/test_job_boards.py`, `JobDetailPage.test.tsx` |
| One user's matches seen by another | Match storage takes `user_id` on every call and the API derives it from the token | `test_each_user_gets_their_own_matches` (mutation-checked) |
| Invented qualifications in scoring | Matching reads only confirmed profile fields, entered experience and preferences; unknown job facts are shown as "not stated", never guessed | `tests/unit/test_matching.py` |
| Forged provenance | Accepting suggestions sends field names only; values are copied server-side from the stored extraction | `test_suggestions_cannot_be_forged_or_applied_when_absent` |

**Audit trail:** registrations, logins (success and failure), logouts, password
events, token reuse, suspensions/reactivations, super-admin creation,
invitations, resume uploads/deletions, and job source changes and syncs are all recorded with actor, target, IP and correlation id.

## Secrets management

* `.env` files are git-ignored; only `.env.example` files (no secrets) are committed.
* Production secrets live in Render's environment settings. `JWT_SECRET_KEY` and
  `CRON_SECRET` are generated by Render (`generateValue`). The cron secret is
  also stored as a GitHub Actions secret; it is never printed in workflow logs.
* Logs never include passwords, tokens, query strings or request bodies.

## Controls added in Phases 3–9

| Area | Control | Proven by |
|---|---|---|
| Job sources | Only the official public job-board APIs of Greenhouse, Lever, Ashby, Workable, SmartRecruiters and Recruitee; no scraping, login or CAPTCHA bypass; one board at a time with a pause. Board names are restricted to `[a-z0-9._-]` (Recruitee, whose name becomes a host name: `[a-z0-9-]` only), so a name can never change the host or path requested. SmartRecruiters needs one request per posting for descriptions: capped at the newest 150, 4 at a time | `test_jobs.py`, `test_job_board_providers.py`, `test_job_boards.py` |
| Adzuna feed | Optional, off until `ADZUNA_APP_ID` and `ADZUNA_APP_KEY` are set (Render env only). The key travels in the query string Adzuna requires; request logs never include query strings, and error messages never include the URL or key. Searches use only desired titles and places (no names, emails or other personal data); at most `ADZUNA_MAX_SEARCHES` (15) a sync with a 3 s pause | `test_adzuna.py`, `test_feeds_and_batch.py` |
| Free remote feeds | Himalayas and Jobicy, through their documented public APIs (no key), within their terms: each job shows "Via Himalayas/Jobicy" in lists and a "Jobs by …" link on its page; Apply uses the feed's own link unchanged; expired listings are skipped and closed on their end date; jobs are only shown to signed-in users, never passed on to other job sites. At most 20 Himalayas and 9 Jobicy requests a sync, with pauses | `test_remote_feeds.py`, `test_feeds_and_batch.py` |
| Add all companies | Super admin only; one board at a time with a pause; stops at 80% of the storage limit so the free database never fills up; one run at a time | `test_feeds_and_batch.py` |
| Jobs added by link | Private to their owner: every read filters by owner (404 for others); the link is stored, never fetched by the server (no SSRF); only `http(s)` links are accepted and shown with `rel="noopener noreferrer"`; plain text only; capped at 200 per user; included in export and account deletion | `test_manual_jobs.py` |
| Applications | **JobPilot never submits.** It prepares a packet from confirmed profile data only; the user applies on the company's site and records it. No third-party credentials are collected | `test_applications.py`, `test_application_packet.py` |
| Apply queue | "Prepare all" creates drafts (PREPARED) only, for the caller's own matches, at most 50 at a time. The user opens the company's form, pastes the answers and submits it themselves, then marks it applied | `test_feeds_and_batch.py`, `ApplyQueuePage.test.tsx` |
| Applications | One application per user and job (unique index); status moves are atomic and limited to `allowed_next` | `test_applications.py` |
| Privacy | Every application, notification, match and automation record is filtered by the caller's `user_id`; another user's id gives 404 | `test_applications_are_private`, `test_tracking.py`, `test_cross_user_access.py` |
| Automation | Off by default; prepares drafts only (status PREPARED, origin AUTOMATION); at most 50 a day (they wait in the Apply queue) and never below score 50; never approves or sends; audited | `test_automation.py` |
| Scheduler | `/internal/cron` is 404 unless `CRON_SECRET` is set and the `X-Cron-Secret` header matches (constant-time); a user's token does not work; each task is guarded by a unique daily run record | `test_cron_endpoint_is_hidden_without_the_secret` |
| Data export | Everything about the user, no secrets (password or token hashes), no one else's data; rate-limited; audited | `test_export_has_all_my_data_and_nothing_else` |
| Account deletion | Password required; hard delete of all user data and GridFS files at once; audit entries pseudonymized; the last super admin cannot delete themselves | `test_deleting_my_account_removes_everything` |
| Dependencies | `pip-audit` and `npm audit` (production deps, high and above) run in CI | `.github/workflows/ci.yml` |
| Accessibility | Every screen the browser tests visit is scanned with axe (WCAG 2.1 AA) at desktop and phone sizes; reduced motion is honoured | `frontend/e2e/journey.e2e.ts` |

### Known gaps

* **No malware scanning of uploads.** No scanner is available on the free
  tier. Files are never executed or rendered server-side and only reach their
  owner. Add ClamAV (or a scanning API) before files are shared with anyone else.
* **Rate limits are per process and in memory.** Fine for one free Render
  instance; with several instances, move them to a shared store.
* **Deleted users stay in job_sources.created_by** as a bare id (no personal data).

## Post-deploy verification checklist

- [ ] `/api/v1/health/ready` returns 200 through the Vercel URL
- [ ] `/docs` returns 404 in production
- [ ] Response headers include HSTS and the CSP
- [ ] Sign up, sign out, sign in, and reload works (refresh cookie set with `Secure; HttpOnly; SameSite=Lax`)
- [ ] The IP in the audit log for your own login is your real public IP (confirms `TRUSTED_PROXY_HOPS`)
- [ ] A USER token gets 403 on `/api/v1/admin/users`
- [ ] `POST /api/v1/internal/cron` without the header returns 404
- [ ] The **Scheduled tasks** workflow run succeeds and **System status** lists its runs
- [ ] **Download my data** gives a ZIP; deleting a test account stops it signing in
