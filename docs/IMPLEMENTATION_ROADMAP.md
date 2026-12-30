# Implementation Roadmap

Status key: ✅ done · 🔜 next · ⏳ later · 🔒 blocked on an external decision or cost

| Phase | Scope | Status |
|---|---|---|
| 0 | Audit (repository was empty, see PROJECT_AUDIT.md) | ✅ |
| 1 | Foundation: config, logging, errors, auth, RBAC, admin users, audit log, design system, app shell, CI, deploy config | ✅ |
| 1b | Invite-only sign-up: admin invitations with copy-link fallback, email best-effort | ✅ |
| 2 | Candidate profile, onboarding, resumes (upload, storage, parsing, verification), job preferences | ✅ |
| 3 | Job discovery: `JobBoardClient` interface, Greenhouse + Lever (more in 11), normalization, deduplication, source health | ✅ |
| 4 | Explainable matching + eligibility | ✅ |
| 5 | Applications: prepared packet, approval, user applies on the company site, outcome tracking | ✅ (assisted: never auto-submits) |
| 6 | Dashboard numbers and chart, notifications | ✅ |
| 7 | Daily scheduled tasks (free: GitHub Actions → API), opt-in automatic drafts, follow-up reminders, admin system status | ✅ |
| 8 | Responsive and accessibility pass (axe scans in browser tests, reduced motion) | ✅ |
| 9 | Data export, account deletion, dependency audits and browser tests in CI | ✅ |
| 10 | Deploy configuration and verification checklist | ✅ ready; deploying needs your accounts (DEPLOYMENT.md) |
| 11 | More job sources: Ashby, Workable, SmartRecruiters, Recruitee; starter list of companies; "Add a job by link" | ✅ |

**Ordering change from the brief:** UI work (Phase 8) is not saved for the end.
Every phase ships its screens using the design system built in Phase 1, so no
feature is "done" without its UI. Phase 8 becomes a final polish and
accessibility pass.

## Phase 2: what was built

**Backend** (`profiles`, `experiences`, `resumes`, `preferences` modules)
* Every user-owned repository method takes `user_id` and filters on it.
* Profile with per-field provenance `{source: USER | RESUME_EXTRACTION,
  resume_id, verified_at}`. The profile only holds confirmed facts: extracted
  values stay on the resume as suggestions until the user accepts them.
* Work experience CRUD (`YYYY-MM` months, no end month = current role, max 50).
* Resumes: PDF/DOCX only, type read from the bytes (extension must agree),
  5 MB cap enforced at the transport layer and again in the service, 10 per
  user, DOCX zip-bomb checks (entry count, ratio, total size), password-
  protected files refused, filenames cleaned. Stored in GridFS; downloads are
  owner-only attachments with `nosniff` and `no-store`.
* Text extraction with `pypdf` / `python-docx` in a worker thread with page,
  character and time caps. Scanned PDFs are reported, not guessed (no OCR).
* Rule-based suggestions: phone, LinkedIn, GitHub, portfolio, and skills from a
  curated list. Job history is not guessed from free text.
* Job preferences (titles, locations, workplace, employment types, minimum
  salary + currency, excluded companies). No automation switches yet.
* `GET /profile/onboarding-status` gives the dashboard real progress.

**Frontend:** Profile page (fields marked "From resume" when accepted from a
resume, experience editor), Resumes page (drag-and-drop upload, browser-side
checks, review dialog with tick-to-accept suggestions, download, default,
delete), Job preferences page, dashboard checklist driven by real data.

**Not done, on purpose:**
* Malware scanning: no scanner exists on the free tier. Mitigation: files are
  never executed or rendered by the server, and are only ever returned to
  their owner as downloads.
* An LLM extraction pass: not needed for the conservative suggestions above;
  revisit in Phase 4 if matching needs richer structure.
* A multi-step onboarding wizard: replaced by the dashboard checklist, which
  links to each screen and shows real completion.
* The per-user resume cap is checked before insert, so two simultaneous
  uploads could exceed it by one. Acceptable at this scale.

## Phase 3: what was built

**Backend** (`app/integrations/job_boards`, `app/modules/jobs`)
* One `JobBoardClient` interface with two clients, both official, public,
  unauthenticated job-board APIs:
  Greenhouse (`boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true`)
  and Lever (`api.lever.co/v0/postings/{board}?mode=json`).
* Normalised `jobs`: title, company, location, workplace (remote / hybrid /
  on-site / unknown), employment type, department, salary (only when the board
  publishes it), plain-text description (HTML stripped, 15,000 characters max),
  apply URL, posted date.
* Sync per board: a lock in the database (no double runs; a stuck lock
  expires after 15 minutes), upsert by `{source_id, external_id}`, jobs that
  disappear from the board are marked closed, closed jobs are deleted after
  30 days, at most 1,000 jobs per board, 25 MB response cap, 30 s timeout.
* Deduplication across boards: the same company + title + location on two
  boards is listed once (`duplicate_of`); if the original closes, the copy
  takes its place.
* Source health for admins: last success, last error, failures in a row, open
  jobs, added/closed counts.
* Adding a board syncs it once; a board that does not exist is rejected with
  a field error and nothing is kept.
* `GET /jobs` search (title/company/team text, location, workplace, job type,
  posted within N days), hiding the user's excluded companies by default.
* `python -m app.cli.sync_jobs` syncs every active board (for a scheduler).

**Frontend:** Jobs page (filters kept in the URL, so Back restores them),
job detail page (description rendered as text, "View on company site" in a new
tab, closed-job notice), admin Job sources page (add by name or pasted link,
health table, Sync now / Sync all, pause/resume, remove with confirmation),
real open-roles count on the dashboard.

**Checked:** against the live GitLab (Greenhouse, 245 jobs) and Palantir
(Lever, 315 jobs) boards in a local database, in Chrome at 1440 px and 390 px.

**Limits, on purpose or by the source:**
* No automatic schedule yet. Render's free tier has no cron; jobs refresh
  when an admin clicks Sync (or runs the CLI). Phase 7 adds the scheduler.
* Greenhouse does not publish employment type, and gives workplace only via
  the location text. Filtering by workplace or job type hides jobs whose board
  does not say.
* Lever does not publish a company name, so the admin types it when adding.
* Search covers title, company and department, not the description.

## Phase 4: what was built

**Backend** (`app/modules/matching`, `app/common/skills.py`)
* Rule-based, explainable scoring; no AI service, so no cost and no
  invented facts. Only confirmed profile data, work experience and job
  preferences are used.
* Score 0–100 from four factors: Role 35 (target titles, or the most recent
  role if none are set; seniority words ignored, generic words like
  "engineer" count half), Skills 35 (the posting's skills from a shared
  vocabulary; spellings like Postgres/PostgreSQL folded; PostgreSQL counts as
  SQL, but Django never counts as Python), Experience 15 (the posting's stated
  minimum years against stated or added-up years, overlaps counted once),
  Location 15. A factor the posting does not inform counts as half.
* Eligibility checks: job still open, company not excluded, workplace,
  job type, location (an on-site/hybrid job outside the user's locations
  fails; remote work listed for another country is flagged, not blocked),
  and pay (only compared in the same currency, yearly or monthly; never
  converted or guessed). A FAIL hides the job from matches unless the user
  asks to see everything.
* Each job's skills and required years are read once at sync time; jobs
  synced earlier are backfilled automatically.
* Matches are stored per user (best 500) and recalculated automatically on
  the next request when the profile, experience, preferences or job list
  change; a per-user lock stops double runs. 560 real jobs score in about
  0.1 s.

**Frontend:** Matches page (score badges, factor chips, "does not fit"
reasons, filters kept in the URL, links to fill profile gaps), a
"How well this fits you" breakdown on every job page, best matches on the
dashboard.

**Known limits:**
* Skills outside the shared vocabulary (about 140 entries) are not compared.
* "Go" is not recognised in postings (it matches "go-to-market"); postings
  must say "Golang".
* Location matching is by words, with a few aliases (Bangalore/Bengaluru,
  UK, US…); unusual spellings may show as a miss.
* Work authorisation is not checked (free text cannot be compared safely).

## Phase 5: what was built

* **Why "assisted", not automatic:** Greenhouse and Lever only accept
  applications through the employer's own API key, and other sites need a
  login or CAPTCHA. JobPilot therefore never submits. It prepares everything
  and the user applies on the company's site, then records it.
* Prepare from any open job: the default resume, a cover letter built only
  from confirmed profile facts (no invented experience), and answers for
  common form fields (name, email, phone, location, links, work authorization,
  years of experience), each with a copy button. Missing answers are listed.
* Statuses: Draft (PREPARED) → Ready to apply (APPROVED) → Applied
  (SUBMITTED) → Interviewing / Offer / Rejected, or Withdrawn at any point.
  Editing an approved packet sends it back for approval. Every change goes to
  a timeline; the key ones to the audit log.
* One application per job (unique index), even if the user and the daily
  automation prepare the same job together.

## Phase 6: what was built

* Dashboard: stat tiles (to do, applied in the last 30 days, response rate,
  strong matches) and an "applied per week" bar chart for the last 8 weeks,
  with a tooltip on hover and keyboard focus and a table view. All numbers
  come from the database; with nothing applied the response rate shows "–".
* Notifications: a bell with the unread count in the header, a notifications
  page, mark one or all as read. Kinds: new strong matches, prepared drafts,
  follow-up reminders. Each has a dedupe key so it is never sent twice.

## Phase 7: what was built

* **Free scheduling:** `.github/workflows/scheduled-tasks.yml` calls
  `POST /api/v1/internal/cron` every 6 hours with `CRON_SECRET`. Same work:
  `python -m app.cli.run_scheduled_tasks`. No paid worker or Redis.
* Daily tasks, each at most once a day (unique run record): sync job boards,
  refresh every active user's matches, prepare drafts for users with
  automation on, and remind about applications with no news for 14 days.
* **Automation page:** off by default; minimum score (50–100) and drafts per
  day (1–50 since Phase 12). It only prepares drafts; approving and applying stay with the
  user. Changes are audited.
* **System status** (admin): job board health, open jobs, failed runs in the
  last 7 days, a warning when the schedule is not configured or has not run
  for 36 hours, and every run with its result.
* Tested on real data: 560 jobs from GitLab and Palantir, one call took
  13 seconds and prepared exactly the daily limit; a second call skipped
  everything.

## Phase 8: what was done

* Browser tests scan every screen they visit with axe (WCAG 2.1 AA) at
  1440 px and on a phone. Problems found and fixed: links distinguished only
  by colour (now underlined unless styled as navigation or buttons), the
  wordmark's blue on the dark sidebar (4.2:1 → 7.4:1), chart tooltips hidden
  with opacity only.
* `prefers-reduced-motion` turns off animations and transitions.
* Fixed a dialog bug: typing in a dialog's field moved focus away after each
  key when the caller passed a new close handler on every render.
* Every new screen checked at 390 px and 1440 px with no horizontal overflow;
  tables become labelled cards on phones.

## Phase 9: what was built

* **Download my data:** a ZIP with every record about the user (no password
  or token hashes, nothing about other users) and their resume files.
* **Delete account:** needs the password; deletes all of the user's data and
  files at once; audit entries are kept with a pseudonym. The only super
  admin cannot delete their own account.
* CI: `pip-audit` and `npm audit`, and an end-to-end job (MongoDB, the real
  API, Chromium) that signs up a user, turns on automation, exports and
  deletes the account, at desktop and phone sizes.

## Phase 10: deploy readiness

* `render.yaml`: Gmail SMTP, a generated `CRON_SECRET`, production safety
  checks (the API refuses to start with weak secrets).
* `docs/DEPLOYMENT.md`: step-by-step for Atlas, Render, Vercel, the GitHub
  schedule secrets, email, and an 8-point verification list.
* Deploying itself needs your Render, Vercel and GitHub accounts; nothing has
  been deployed or pushed.

## Phase 11: more job sources

* **Four more providers**, each through its official public API (no key):
  Ashby (`api.ashbyhq.com/posting-api/job-board/{board}`), Workable
  (`apply.workable.com/api/v1/widget/accounts/{account}`), SmartRecruiters
  (`api.smartrecruiters.com/v1/companies/{company}/postings`, paged; full
  descriptions for the newest 150 postings, the rest keep a short summary) and
  Recruitee (`{company}.recruitee.com/api/offers/`). Ashby and Recruitee
  publish salaries, which matching uses.
* **Starter list** (`app/modules/jobs/suggestions.py`): 43 companies whose
  boards were checked on 2026-12-28, shown under **Job sources → Popular
  companies** with one-click **Add**.
* **Add a job by link** (`POST /jobs/manual`): for jobs on LinkedIn, Naukri or
  any site without a public API. The user pastes the link and copies in the
  details; the server never opens the link. The job is private to the user,
  matched, preparable, removable, and included in data export and deletion.

**Checked:** live syncs of Sarvam AI (Ashby, 50 jobs), Hugging Face (Workable,
7), bunq (Recruitee, 20), Freshworks (SmartRecruiters, 116, 28 s), Groww and
Meesho through the API; axe scans and no overflow at 1440 px and 390 px.
Mutation checks: removing any of the five ownership filters fails a test.

**Why not LinkedIn or Naukri directly:** both forbid automated collection in
their terms and need a login (often with CAPTCHA). Adding by link covers
these jobs without breaking those rules.

**Known limits (all phases):**
* No automatic submission (see Phase 5).
* Free Render sleeps when idle: the first request after a while takes up to a
  minute. The schedule wakes it.
* GitHub may delay scheduled runs or pause them after 60 days without commits;
  System status warns.
* Uploaded files are not malware-scanned (no free scanner).
* Rate limits are in memory, so they reset when the API restarts.
* Companies move between job-board providers; a starter-list entry can go
  stale. Adding it then reports "board not found" and saves nothing.

## Phase 12: more companies, a search feed and the apply queue

* **152 popular companies**: about 450 company names were tried against all six
  board providers on 2026-12-28; 183 boards answered, and 152 are on the list
  (boards with fewer than 3 jobs, or a name shared with a different company,
  were left out). Grouped India / AI / other. **Add all** adds them in the
  background and stops at 80% of database storage.
* **Adzuna search feed** (`app/integrations/job_boards/adzuna.py`): official
  API, free key, off until the key is set. Searches come from users' job
  preferences. **Not checked against the live API**: adzuna.com could not be
  reached from the build network, so it was built from Adzuna's documented
  format and tested against fakes. Check the first live sync after adding the
  key.
* **Apply queue** (`/app/apply`): **Prepare all** drafts applications for every
  match above a chosen score (up to 50 at a time); each queued job has **Open
  application form**, **Show answers to paste** (copy buttons, resume download,
  cover letter) and **I've applied**. The user still submits every form.

* **Free remote feeds**: Himalayas (`himalayas.py`, searched with users'
  desired titles, India) and Jobicy (`jobicy.py`, India, Asia-Pacific and
  anywhere), no key. Checked live on 2026-12-28: 100 and 192 jobs. Jobs close
  on their published end date (`expires_at`).
* **Automation** may now prepare up to 50 drafts a day (was 10); they wait in
  the Apply queue.

**Checked:** backend tests (ruff, mypy, pytest), frontend tests, tsc, oxlint,
build; the apply queue flow end to end in a browser (prepare 3, show answers,
mark one applied) with axe scans and no overflow at 1440 px and 390 px.
Mutation checks: removing the storage guard fails a test; putting the Adzuna
key in an error message fails a test.

## Definition of done (applies to every phase)

Backend + frontend + persistence + authz + validation + error states + tests
that ran and passed + responsive UI checked at 390px and 1440px + docs and
deploy config updated.
