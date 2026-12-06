# Testing and verification

## Latest local run

| Check | Result | Scope |
| --- | --- | --- |
| Python `compileall` | Passed | Backend and seed modules compile. |
| Backend Pytest | Passed: 17 tests | API, access scoping, roster version compare/edit, date-window reoptimization request/fallback behavior, validation, saved scope persistence, a real scoped CP-SAT solve, health revision reporting, calendar exceptions, and seed behavior against isolated SQLite. |
| Alembic and seed | Passed | Fresh temporary SQLite database migrated to head and seeded with 36 employees, 15 brands, 4 pods, and 8 processes. |
| TypeScript typecheck | Passed | `npm run typecheck`. |
| ESLint | Passed | `npm run lint`. |
| Vitest | Passed: 4 tests | Unauthenticated route, roster calendar day detail/navigation, and date-window reoptimization submission behavior. |
| Vite production build | Passed | `npm run build`; current local bundle built successfully. |
| Playwright E2E | Passed: 1 flow | Manager login, dashboard, employee directory, comp-off workflow, and roster-calendar screen against a temporary seeded SQLite database. |
| Local CP-SAT scenario | Passed | 36-person seed, UrbanWear scope: `OPTIMAL`, 93 assignments, validator valid, zero critical/error findings; 12 preferred-off warnings. |
| Supabase schema/RLS | Applied | Dedicated project has schema, seed, RLS, Auth hook, dedicated API role, and Alembic marker. The last security advisor read showed no RLS-disabled public tables. The user confirmed a later Auth security change, but the current setting cannot be read back through the available connection. |
| Live frontend deployment | Passed | Vercel reported deployment for source `f1a74d8` completed successfully; the public URL returns HTTP 200. |
| Render API health | Partial | `/health` returns HTTP 200 and confirms PostgreSQL connectivity; `/openapi.json` includes reoptimization. The public response still lacks the `revision` field added in `f1a74d8`, so the latest backend code is not confirmed live yet. |
| Production CORS/API routing | Passed | An OPTIONS preflight from the production Vercel origin returned HTTP 200 and the expected `Access-Control-Allow-Origin`. |
| Hosted GitHub Actions CI | Passed | [Run 47601929576](https://github.com/Suman7998/Smart-Roster-Management-System/actions/runs/47601929576) passed backend checks, frontend checks, and PostgreSQL-backed Playwright for `f1a74d8`. |
| Production Supabase login/API | Not verified | The first Super Admin invitation was issued and its profile linked to the seeded organization. A real authenticated production session is still needed to verify sign-in and role-protected workflows. |
| Live CP-SAT roster generation | Not verified in production | A real local CP-SAT solve passes; a production solve needs authenticated access and the latest backend commit deployed on Render. |

Backend checks used the pure-Python SQLAlchemy test environment because Windows application control blocks the native SQLAlchemy extension in the general Python installation. Local Playwright used an isolated temporary SQLite database; hosted CI also passed its PostgreSQL-backed smoke flow. These results do not substitute for a live authenticated Supabase API/solver check.

## Commands

From `backend/`:

```powershell
python -m compileall app scripts
python -m pytest -q
alembic upgrade head
python -m scripts.seed
```

From `frontend/`:

```powershell
npm run typecheck
npm run lint
npm test -- --run
npm run build
npm run test:e2e
```

The E2E configuration starts the API and Vite server and defaults to a local PostgreSQL URL. For an isolated SQLite run, set `DATABASE_URL` to a disposable temp database, migrate and seed it first, and set `ROSTER_PYTHON` to the Python executable containing the backend test dependencies. Never point automated tests at the production tenant.

## GitHub Actions

`.github/workflows/ci.yml` runs the backend checks, frontend type/lint/unit/build checks, and the seeded PostgreSQL-backed Playwright smoke flow for pushes to `main` and pull requests. The latest hosted run on `f1a74d8` passed all three jobs: [GitHub Actions run 47601929576](https://github.com/Suman7998/Smart-Roster-Management-System/actions/runs/47601929576).

## Coverage limits

The current E2E suite is a single manager navigation smoke flow. Automated tests do not yet cover all five user roles end-to-end, the complete approval/publish lifecycle, every date-window solver edge case, or live Supabase Auth. The deployed PostgreSQL-backed API health and route availability are verified, but the latest backend source, authenticated database workflows, and a production roster solve remain unverified until Render serves `f1a74d8` and a real user session is available.
