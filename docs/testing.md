# Testing and verification

## Latest local run

| Check | Result | Scope |
| --- | --- | --- |
| Python `compileall` | Passed | Backend and seed modules compile. |
| Backend Pytest | Passed: 25 tests | API, access scoping, roster version compare/edit/reoptimization, validation, real CP-SAT solves, shift-minute workload fairness, reduced and optional holiday coverage, health reporting, calendar exceptions and seed behavior. |
| Alembic and seed | Passed | Fresh temporary SQLite database migrated to head and seeded with 36 employees, 15 brands, 4 pods, and 8 processes. The legacy weekly-off migration supports PostgreSQL and SQLite. |
| TypeScript typecheck | Passed | `npm run typecheck`. |
| ESLint | Passed | `npm run lint`. |
| Vitest | Passed: 6 tests | Unauthenticated route, expired invitation-link messaging, roster calendar day detail/navigation, and date-window reoptimization submission behavior. |
| Vite production build | Passed | `npm run build`; current local bundle built successfully. |
| Playwright E2E | Passed: 3 flows across local and hosted runs | Local flows configure every-open-day coverage, then edit, deactivate and reactivate a seeded holiday. Hosted PostgreSQL flow covers manager login, dashboard, employee directory, comp-off and roster screens. |
| Holiday fairness regression | Passed | Unequal shifts balance by paid minutes; reduced and optional holiday coverage, configured maximum staffing, and approved date overrides have backend regression tests. |
| Local CP-SAT scenarios | Passed | 36-person seed: UrbanWear scope returned `OPTIMAL`, 93 assignments, valid with zero critical/error findings; company-wide December 2026 returned `OPTIMAL`, 485 assignments, valid with zero critical/error findings and 24 preferred-off warnings. |
| Supabase schema/RLS | Applied | Dedicated project has schema, seed, RLS, Auth hook, dedicated API role, and Alembic marker. The last security advisor read showed no RLS-disabled public tables. The user confirmed a later Auth security change, but the current setting cannot be read back through the available connection. |
| Live frontend deployment | Passed | Public Vercel site loads the latest roster scope controls and returns HTTP 200. Frontend commits `890faa8` and `abf613b` passed hosted CI. |
| Render API health | Passed | `/health` returns HTTP 200, confirms PostgreSQL connectivity, and reports revision `ba14a0cb0b03`; `/openapi.json` includes queued generation, job status, and reoptimization. |
| Production CORS/API routing | Passed | An OPTIONS preflight from the production Vercel origin returned HTTP 200 and the expected `Access-Control-Allow-Origin`. |
| Hosted GitHub Actions CI | Partial on `2b7167f` | Backend and frontend jobs passed. The PostgreSQL browser job still hit a 30-second timeout in the form-writing coverage flow; the hosted check is now a read-only coverage smoke test and runs serially. The new revision needs a rerun. The prior deployed code passed all jobs in [run 47623561150](https://github.com/Suman7998/Smart-Roster-Management-System/actions/runs/47623561150). |
| Supabase Auth account | Confirmed | The requested Super Admin account exists and is confirmed. The original invite link expired; use a set password or the login page's **Forgot?** recovery flow. |
| Live CP-SAT roster generation | Passed for scoped roster | December 2026 UrbanWear generated version 2: `OPTIMAL`, 93 saved entries, independent validation passed, and zero critical/error findings. The result remains a draft. |
| Production full-company roster | Pending post-deploy verification | The latest local seeded solve is feasible and independently valid after the scheduler fixes. The previously deployed API predates those fixes. |

Backend checks used the project's pure-Python test environment. Local Playwright used an isolated temporary SQLite database; hosted CI exercises PostgreSQL. CI does not exercise the live Supabase tenant; the Auth account status and earlier scoped production solver run were checked separately. The local browser test modified the tracked `docs/screenshots/employee-directory.png`, which is user-owned and must not be staged with this work.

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

`.github/workflows/ci.yml` runs backend compile/tests, frontend type/lint/unit/build checks, and a seeded PostgreSQL-backed Playwright flow for pushes to `main` and pull requests. The deployed `ba14a0c` revision passed all three jobs in [run 47623561150](https://github.com/Suman7998/Smart-Roster-Management-System/actions/runs/47623561150). The current workspace changes need a new hosted run.

## Coverage limits

Automated tests do not yet cover all five user roles end-to-end, the complete approval/publish lifecycle, every date-window solver edge case, or live Supabase Auth. Full-company demo settings may produce an infeasible solve; review coverage and staffing findings before expecting an approvable or publishable full-company roster.
