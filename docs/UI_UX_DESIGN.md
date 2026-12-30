# UI/UX Design System

Source of truth: `frontend/src/styles/tokens.css`. Components never hard-code a
color, size or shadow.

## Direction

Calm, precise, trustworthy, like a flight instrument panel: a deep navy
sidebar (`--surface-sidebar`), a bright "signal" blue for actions
(`--color-brand-600`), and generous white space. The product automates
something personal (a job search), so the interface emphasises **clarity and
control** over decoration: every automated action is explained, and nothing
shows a number that is not real.

## Tokens

| Group | Tokens |
|---|---|
| Brand | `--color-brand-50/100/500/600/700/900` |
| Neutrals | cool slate `--color-neutral-0 … 950` |
| Status | `success`, `warning`, `danger`, `info` (50 for surfaces, 600 for text/icons) |
| Semantic | `--surface-*`, `--text-*`, `--border-*`, `--action-primary(-hover)`, `--focus-ring` |
| Type | system "Inter-like" stack; scale `xs 12 · sm 14 · md 16 · lg 18 · xl 22 · 2xl 28 · 3xl 36 · 4xl fluid` |
| Spacing | 4px grid: `--space-1 … --space-16` |
| Radius | `sm 6 · md 10 · lg 14 · full` |
| Shadow | `xs · sm · md · lg` |
| Motion | `fast 120ms · normal 200ms`, standard easing; disabled under `prefers-reduced-motion` |
| Layout | sidebar 256px, top bar 64px, content max 1200px, touch target 44px |

**Breakpoints:** `sm 640` · `md 768` · `lg 1024` (permanent sidebar) · `xl 1280`.
Design is mobile-first: base styles target phones; `min-width` queries add layout.

## Components (built)

| Component | File | Notes |
|---|---|---|
| Button | `components/ui/Button.tsx` | primary / secondary / ghost / danger; sm/md/lg; loading state with `aria-busy`; leading/trailing icons |
| TextField, PasswordField, SelectField | `FormField.tsx` | label, hint and error wired with `aria-describedby`; 16px text (no iOS zoom); show/hide password |
| Alert, Badge, Card, EmptyState, PageHeader | `Feedback.tsx` | shared tones; errors use `role="alert"` |
| Dialog | `Dialog.tsx` | focus trap, Escape, focus restore; **bottom sheet on phones** |
| Data table | `DataTable.module.css` | table on md+, **cards with labels on phones** |
| Pagination, Spinner | | |
| AppShell | `layout/AppShell.tsx` | permanent sidebar ≥1024px; drawer with scrim below; skip link |
| AuthLayout | `layout/AuthLayout.tsx` | brand panel + form on desktop; form only on phones |

## Screens

| # | Screen | Status |
|---|---|---|
| 1 | Landing | ✅ |
| 2–4 | Registration, Login, Forgot password (+ Reset password) | ✅ |
| 9 | Main dashboard | ✅ (setup checklist + account; statistics arrive with real data in Phase 6) |
| 17 | Account settings (profile, timezone, password) | ✅ |
| 18–19 | Admin dashboard / user management | ✅ user management; ⏳ admin overview |
| — | Admin audit log | ✅ |
| 5–8 | Onboarding, profile, resumes, preferences | Phase 2 |
| 10–12 | Job discovery, job details, matching analysis | Phases 3–4 |
| 13–15 | Application history, details, automation settings | Phases 5–7 |
| 16 | Notifications | Phase 6 |
| 20 | Admin system monitoring | Phase 7 |

Navigation lists **only screens that exist**, so there are no dead links.

## UX rules

1. Every data view has four states: **loading** (spinner, previous data kept while paging), **empty** (icon, explanation, next step), **error** (message + Retry), **success**.
2. Every action gives feedback: inline alert, button loading state, list refresh.
3. Destructive actions need a confirmation dialog with a reason when it is audited.
4. Forms validate on the client for speed. Server field errors map back to the field.
5. Accessibility: visible focus ring, labelled controls, `aria-invalid`, skip link, 44px touch targets, WCAG AA contrast for text tokens.
6. Phones: no horizontal scroll (checked automatically in screenshots), thumb-reachable bottom sheets, full-width primary buttons, safe-area insets.

## Verification done in Phase 1

Headless-Chrome screenshots at 390×844 (iPhone 14 size) and 1440×900 for the
landing, login, register, dashboard, admin users (table and card modes) and
mobile drawer views. `scrollWidth > innerWidth` was false on every screen.
