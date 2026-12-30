# JobPilot AI

A multi-user job discovery and application platform: it matches jobs to a
verified candidate profile, explains every match, and prepares applications
for you to review. It never submits on your behalf; you apply on the
company's own site.

**Current state: all phases (1–12) are built and tested; deploying is the
last step, done from your own Render, Vercel and GitHub accounts** (see
[`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md)).

What it does: invite-only accounts with secure sessions, roles, admin tools
and an audit log; a candidate profile, work history, resume parsing with
suggestions you confirm, and job preferences; jobs from company boards on
Greenhouse, Lever, Ashby, Workable, SmartRecruiters and Recruitee (with a
starter list of 152 companies you can add in one click), free remote-job feeds
(Himalayas and Jobicy) and an optional Adzuna feed (free key), plus jobs you add by link from sites like LinkedIn
or Naukri; explainable matching; prepared applications (resume, cover letter
from your own profile, form answers) that you approve, apply for and track; an
apply queue that prepares all your strong matches at once and gives you each
form link with answers to paste; a dashboard, notifications and follow-up reminders; optional daily
automation that prepares drafts (never sends); data export and account
deletion. See [`docs/IMPLEMENTATION_ROADMAP.md`](docs/IMPLEMENTATION_ROADMAP.md).

## Repository layout

```
backend/            FastAPI + PyMongo async API          → deployed to Render
  app/core/         config, logging, errors, middleware, security
  app/db/           Mongo client, collection names, indexes
  app/api/          dependency injection + authorization, v1 router
  app/modules/      one folder per feature: router → service → repository
  app/integrations/ outside systems (email, resume storage, job boards)
  app/cli/          operator commands (create_super_admin, sync_jobs,
                    run_scheduled_tasks, check_connections)
  tests/            unit/ and integration/ (real MongoDB)
frontend/           React + Vite + TypeScript SPA        → deployed to Vercel
  src/styles/       design tokens
  src/components/   ui/ (design system) and layout/ (shell)
  src/features/     one folder per feature: api/, pages/, components/
  src/lib/          http client, hooks, formatters
  e2e/              Playwright browser tests with accessibility scans
docs/               architecture, API, database, security, UI/UX, deployment
render.yaml         Render blueprint (backend)
.github/workflows/  CI (lint, types, tests, audits, browser tests) and the
                    daily scheduled-tasks call
```

## Quick start (local)

```bash
# Backend: http://localhost:8000/docs
cd backend && python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt && cp .env.example .env   # set MONGODB_URI
uvicorn app.main:app --reload

# Frontend: http://localhost:5173
cd frontend && npm install && npm run dev

# First admin
cd backend && python -m app.cli.create_super_admin --email you@example.com --name "You"
```

## Deploy

Follow [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md): Atlas → Render (blueprint) →
Vercel (root `frontend`) → set two environment variables. The only secret you
provide is your MongoDB connection string.

## Documentation

| Doc | What it covers |
|---|---|
| [PROJECT_AUDIT](docs/PROJECT_AUDIT.md) | Starting state, what exists, test results, known risks |
| [SYSTEM_ARCHITECTURE](docs/SYSTEM_ARCHITECTURE.md) | Components, layering, sessions, workers, decisions |
| [IMPLEMENTATION_ROADMAP](docs/IMPLEMENTATION_ROADMAP.md) | Phases, status, next steps |
| [DATABASE_DESIGN](docs/DATABASE_DESIGN.md) | Collections, indexes, ownership, migrations |
| [API_DESIGN](docs/API_DESIGN.md) | Conventions, endpoints, error format |
| [SECURITY_PLAN](docs/SECURITY_PLAN.md) | Controls and the tests that prove them |
| [UI_UX_DESIGN](docs/UI_UX_DESIGN.md) | Tokens, components, screens, UX rules |
| [DEPLOYMENT](docs/DEPLOYMENT.md) | Step-by-step production setup |
| [CODING_CONVENTIONS](docs/CODING_CONVENTIONS.md) | Naming, comments, structure rules |
