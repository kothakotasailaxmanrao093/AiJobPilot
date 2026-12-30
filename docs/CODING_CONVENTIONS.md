# Coding Conventions

These conventions apply to every change, and CI enforces the mechanical ones.

## Naming

| Thing | Backend (Python) | Frontend (TypeScript/React) |
|---|---|---|
| Files | `snake_case.py`, named by role: `router.py`, `service.py`, `repository.py`, `schemas.py`, `models.py` | Components `PascalCase.tsx`; everything else `camelCase.ts`; styles `Component.module.css`; tests `*.test.ts(x)` |
| Folders | `snake_case`, one per feature under `app/modules/` | `camelCase`, one per feature under `src/features/` |
| Classes / components | `PascalCase` (`UserRepository`, `AuthService`) | `PascalCase` (`AdminUsersPage`) |
| Functions / methods | `snake_case` verbs: `find_by_email`, `revoke_all_for_user` | `camelCase` verbs: `listUsers`, `handleSubmit` |
| Booleans | `is_`/`has_` prefix: `is_active` | `is`/`has` prefix: `isLoading` |
| Constants | `UPPER_SNAKE_CASE` | `UPPER_SNAKE_CASE` |
| Enums | `StrEnum` with `UPPER_SNAKE` values | string-literal unions (`'USER' \| 'SUPER_ADMIN'`) |
| Private | leading `_` | not exported |
| API JSON fields | `snake_case` | consumed as-is (`user.full_name`); types mirror the backend schemas |
| Mongo | plural collections, `snake_case` fields, `_id` exposed as `id` | — |

Name for intent, not type: `refresh_token_expires_at`, not `dt2`. No
abbreviations except well-known ones (`id`, `url`, `api`, `ip`, `jwt`).

**Method naming by layer**
* Repository: `create`, `find_by_*`, `search`, `update_*`, `count_*`, `revoke_*`, `consume_*` (data words).
* Service: use-case verbs: `register`, `login`, `suspend_user`, `request_reset`.
* Router: the HTTP action, matching the path: `list_users`, `suspend_user`, `get_current_user_account`.

## Comments

* **Module docstring** on every module: what it is for, and anything surprising.
* **Docstrings** on public classes and functions when the name alone does not
  say *why* or *what the contract is* (e.g. "atomically marks the session as
  rotated so two refreshes cannot both succeed").
* **Inline comments explain why**, never what: `# Check the policy before consuming, so a weak password does not burn the link.`
* No commented-out code, no `TODO` without a roadmap phase, no comments that restate the code.

## Structure rules

* Routes contain no business logic. Services contain no HTTP. Repositories contain no rules.
* Every user-owned query takes `user_id` and filters on it.
* Request bodies extend `ApiModel` (rejects unknown fields). Responses are explicit schemas, never raw documents.
* Raise `AppError` subclasses. Never `HTTPException` from services, and never bare `except:`.
* One HTTP client in the frontend (`lib/api/httpClient.ts`). Feature API modules live in `features/<x>/api/`.
* Styles use tokens (`var(--space-4)`), never raw hex or px for color and spacing.
* Every list or data screen handles the loading, empty, error and success states.

## Tooling

| | Backend | Frontend |
|---|---|---|
| Format | `ruff format` | (Vite defaults; Prettier can be added) |
| Lint | `ruff check` (incl. bandit security rules, naming, bugbear) | `oxlint` (incl. React hooks rules) |
| Types | `mypy --strict` | `tsc -b` (`strict`) |
| Tests | `pytest` (+ real MongoDB for integration) | `vitest` + Testing Library |

## Git

Branch from `main` (`feature/resume-upload`, `fix/refresh-race`). Commit
messages are imperative ("Add resume upload validation"). CI must be green
before merging.
