# Project Audit — Phase 0

**Date:** 2026-12-28
**Scope:** the repository at `AutomatedJobApplierAPP/`

## 1. Finding: there was no existing implementation

The brief said a Phase 1 implementation (FastAPI + MongoDB + React/Vite) already
existed. The repository folder was **empty**: no files, no git history. A search
of the home directory found no other JobPilot project.

So there was nothing to audit for bugs, security weaknesses or duplication.
Phase 1 was built from scratch in this session using the technology the brief
specified. Nothing existing could be broken, and no migration was needed.

> If an earlier implementation exists somewhere else (another machine, a GitHub
> repo), point me to it. I will audit it against this baseline and merge
> anything worth keeping.

## 2. What exists now (end of Phase 1)

| Area | State | Evidence |
|---|---|---|
| Backend foundation (config, logging, errors, middleware) | Done | `backend/app/core/` |
| MongoDB lifecycle + indexes (incl. TTL) | Done | `backend/app/db/` |
| Registration, login, refresh rotation, logout | Done | `backend/app/modules/auth/` |
| Forgot / reset / change password | Done | same, plus `users/service.py` |
| RBAC (USER, SUPER_ADMIN) + CLI bootstrap | Done | `api/dependencies.py`, `cli/create_super_admin.py` |
| Admin: list/search/filter users, suspend, reactivate | Done | `modules/admin/` |
| Audit log (security + admin events) | Done | `modules/audit/` |
| Health: liveness + readiness | Done | `modules/health/` |
| Frontend: design tokens + component library | Done | `frontend/src/styles`, `components/ui` |
| Frontend: landing, auth screens, dashboard, account, admin users, audit log | Done | `frontend/src/features/` |
| Responsive shell (sidebar → mobile drawer, table → cards) | Done, verified by screenshots at 390px and 1440px | `components/layout/` |
| Deployment config (Render, Vercel, CI) | Written; **not yet deployed** | `render.yaml`, `frontend/vercel.json`, `.github/workflows/ci.yml` |
| Profile, resumes, jobs, matching, applications, workers | Not started (Phases 2–7) | `docs/IMPLEMENTATION_ROADMAP.md` |

## 3. Test results (actually run)

| Suite | Result | Command |
|---|---|---|
| Backend unit + integration, against a real MongoDB 8.0 | **89 passed** | `MONGODB_TEST_URI=mongodb://localhost:27017 pytest` |
| Backend lint / format / strict types | clean | `ruff check`, `ruff format --check`, `mypy app` (strict) |
| Frontend unit / component | **25 passed** | `npm test` |
| Frontend types / lint / production build | clean | `tsc -b`, `oxlint src`, `npm run build` |
| Full-stack smoke (uvicorn + Vite proxy + CLI) | passed | register → refresh cookie → `/me` → USER blocked from admin (403) → admin lists users and audit log |
| Browser check (headless Chrome, 390px and 1440px) | no horizontal overflow on any screen; session survives reload | screenshots reviewed |

To check that the security tests can actually fail, I broke two controls on
purpose: letting registration accept unknown fields, and skipping the
suspended-account check. The tests caught both (3 failures), and passed again
once the code was restored.

## 4. Architecture assessment (of what was built)

* **Modular monolith**, split by feature (`modules/auth`, `users`, `admin`,
  `audit`, `health`). Each module has `router` → `service` → `repository`.
  Routes hold no business logic.
* **Dependency injection** through FastAPI `Depends` providers in one file
  (`api/dependencies.py`). Tests can override any provider.
* **Integrations behind protocols** (`EmailSender`, `RateLimiter`), so providers
  can change without touching services.
* This is the right shape for the current size. Workers (Phase 7) reuse the same
  services and repositories in a separate process.

## 5. Known risks and technical debt (deliberate, tracked)

| Item | Why it is acceptable now | When it is resolved |
|---|---|---|
| Rate limiter is in-memory | Correct for one API instance | Phase 7: Redis-backed `RateLimiter` |
| Free Render instance sleeps when idle | Fine for development; cold start is about 1 minute | Before launch: paid instance (see DEPLOYMENT.md) |
| Email backend defaults to `console` | No SMTP provider chosen yet | Set `EMAIL_BACKEND=smtp` and the provider keys |
| `TRUSTED_PROXY_HOPS=2` is based on documented proxy behaviour, not observed | Cannot be verified before the first deploy | Check the client IPs in the audit log after deploy |
| No account deletion / data export yet | Needs profile and resume data to exist first | Phase 9 |
| No end-to-end browser test suite in CI | Smoke and browser checks were run by hand this phase | Phase 9 (Playwright in CI) |

## 6. Recommended sequence

Follow `docs/IMPLEMENTATION_ROADMAP.md`: Phase 2 (candidate profile + resumes)
is next. It needs a private object-storage bucket and a malware-scanning
approach decided first (see SYSTEM_ARCHITECTURE.md §6).
