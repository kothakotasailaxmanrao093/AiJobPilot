# System Architecture

## 1. Overview

```
                ┌──────────── Vercel ────────────┐
 Browser ─────▶ │ React SPA (static)             │
 (desktop /     │ /api/*  ──rewrite──┐           │
  mobile)       └────────────────────┼───────────┘
                                     ▼
                ┌──────────── Render ────────────┐
                │ jobpilot-api  (FastAPI)        │──▶ MongoDB Atlas
                │                                │    (resume files too, in GridFS)
                └────────────────────────────────┘──▶ Job sources (public job-board APIs)
                         ▲                        ──▶ Gmail SMTP (email)
                         │ POST /internal/cron (X-Cron-Secret), every 6 hours
                ┌── GitHub Actions schedule ──┐
                └─────────────────────────────┘
```

**The browser only ever talks to its own origin.** Vercel forwards `/api/*` to
Render. As a result:

* the refresh cookie is first-party (`SameSite=Lax`), so Safari/iOS tracking
  protection does not block it;
* CORS is not involved in production;
* only one URL needs to change when moving the API (in `vercel.json`).

## 2. Backend structure

```
backend/app/
  main.py               app factory + lifespan (Mongo client, indexes, singletons)
  core/                 cross-cutting: config, logging, errors, middleware,
                        rate limiter, client IP, security/{passwords,tokens}
  db/                   client lifecycle, collection names, index definitions
  api/                  dependency wiring (DI + authorization), v1 router
  common/               shared schemas (ApiModel, Page, PageQuery)
  integrations/         adapters to outside systems (email; later storage, job sources)
  modules/<feature>/    router.py → service.py → repository.py, plus models/schemas
  cli/                  operator commands (create_super_admin)
```

**Layering rules**

| Layer | May depend on | Must not |
|---|---|---|
| `router` | service, schemas, `api.dependencies` | query the database, contain business rules |
| `service` | repositories, other services, integrations (via protocols) | know about HTTP (no `Request`/`Response`) |
| `repository` | `db`, models | contain business rules |
| `integrations` | `core.config` | import from `modules` |

Errors: services raise `AppError` subclasses (`core/errors.py`). One handler
turns them into `{"error": {code, message, correlation_id, details}}`.

## 3. Frontend structure

```
frontend/src/
  main.tsx, app/        entry, route table, 404
  config/env.ts         the only reader of import.meta.env
  styles/               tokens.css (design tokens), base.css
  lib/api/              httpClient (token, refresh-retry, errors), ApiError, Page<T>
  lib/hooks/            useApiResource (loading/error/data)
  components/ui/        design-system components (Button, fields, Dialog, ...)
  components/layout/    AppShell, AuthLayout, navigation config
  features/<feature>/   api/, pages/, components/, context/ per feature
  test/                 setup + helpers
```

Features never call `fetch` directly. They go through `lib/api/httpClient.ts`.

## 4. Authentication and session design

| Token | Lifetime | Where it lives | Notes |
|---|---|---|---|
| Access JWT (HS256) | 15 min | JS memory only | `iss`/`aud`/`type` checked; algorithm pinned |
| Refresh token (opaque, 256-bit) | 14 days | httpOnly, Secure cookie, `Path=/api/v1/auth` | Stored as SHA-256 only; rotated on every use |

* **Rotation with reuse detection:** each refresh consumes its token atomically
  and issues the next one in the same *family*. If a consumed token is replayed
  (after a 10 s grace for concurrent tabs), the whole family is revoked and the
  event is audited.
* **Every request re-reads the user** from MongoDB. A suspension or role
  change therefore takes effect immediately, not when the token expires.
* Password change/reset revokes other sessions.

## 5. Scheduled work (Phase 7, built for the free tier)

There is no always-on worker and no Redis: the free Render plan has neither,
and at about 5 users they are not needed.

* **Trigger:** a GitHub Actions schedule calls `POST /api/v1/internal/cron`
  every 6 hours with a secret header (the same work runs from
  `python -m app.cli.run_scheduled_tasks`). The request wakes a sleeping free
  instance first.
* **Tasks** (`app/modules/automation/service.py`, `ScheduledTasks.run_all`):
  sync job boards; refresh every active user's matches (which also sends
  "new strong matches" notifications); prepare drafts for users who turned
  automation on; send follow-up reminders. They run one after another inside
  the request: about 15 seconds for 560 jobs and two boards.
* **Once a day, safely:** before a task runs it inserts a run record whose
  unique index `{user_id, run_type, local_date}` allows one per day (per user,
  by the user's own timezone). Extra calls, two schedulers firing together or
  a retried workflow all skip work already done.
* **Failures:** one task failing is recorded (FAILED, with the error class
  only) and the next still runs; the admin **System status** page shows failed
  runs and warns when the schedule has not run for 36 hours. A task stopped
  mid-way is not retried the same day.
* **Matching** stays on demand as well: it recalculates on the next request
  when its inputs change, with its own per-user lock (`match_runs`).

**When to change this:** if runs grow past a few minutes (many users or
boards), move `ScheduledTasks` into a Render background worker or cron job
(paid). The code does not change; only what calls it.

## 6. Integrations and their contracts

| Integration | Interface | First implementation | Notes |
|---|---|---|---|
| Email | `EmailSender` | Console, SMTP | Any SMTP provider works |
| Rate limiting | `RateLimiter` | In-memory (one instance) | A shared store if the API ever runs on several instances |
| File storage | `ResumeFileStorage` | **MongoDB GridFS** (built; `integrations/storage/resume_file_storage.py`) | Every read/delete is owner-scoped; files stream through the API after an ownership check, never public; swap to S3 later behind the same interface |
| Malware scan | not built (no free scanner) | ClamAV sidecar or a scanning API | Needed before files are shared with anyone but their owner; see SECURITY_PLAN.md |
| Job sources | `JobBoardClient` (Phase 3) | Public job-board APIs of Greenhouse, Lever, Ashby, Workable, SmartRecruiters, Recruitee; users add other jobs by link (stored, never fetched) | One source failing never stops the others |
| Application submission | none (by design) | Prepared packet; the user applies on the company's site | Greenhouse and Lever only accept applications through the employer's own API key, so JobPilot cannot submit for users |

## 7. Key decisions

| Decision | Why |
|---|---|
| Modular monolith over microservices | One team, one deploy; module boundaries keep a later split possible |
| PyMongo `AsyncMongoClient` (not Motor) | Motor is deprecated in favour of PyMongo's native async API |
| Resume files in MongoDB (GridFS), not object storage | No extra paid service; free-tier limits of S3/R2 were a blocker. Cost: shares Atlas's 512 MB, so file size and count are capped and usage is monitored |
| Same-origin API via Vercel rewrite | First-party cookies, no CORS in production, mobile Safari compatible |
| Opaque refresh tokens stored hashed | Revocable, and a database leak does not leak usable tokens |
| Argon2id for passwords | Current OWASP recommendation |
| CSS Modules + design tokens, no UI kit | A distinctive look, a small bundle, full control over responsive behaviour |
