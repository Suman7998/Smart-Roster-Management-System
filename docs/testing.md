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
| Live frontend deployment | Passed | Public Vercel site loads the latest roster scope controls and returns HTTP 200. Frontend commits `890faa8` and `abf613b` passed hosted CI. |
| Render API health | Passed | `/health` returns HTTP 200, confirms PostgreSQL connectivity, and reports revision `189c1a9ae75b`; `/openapi.json` includes reoptimization. |
| Production CORS/API routing | Passed | An OPTIONS preflight from the production Vercel origin returned HTTP 200 and the expected `Access-Control-Allow-Origin`. |
| Hosted GitHub Actions CI | Passed | [Run 47608330090](https://github.com/Suman7998/Smart-Roster-Management-System/actions/runs/47608330090) passed for `abf613b`; it includes the backend, frontend, and PostgreSQL-backed Playwright jobs. |
| Production Supabase login/API | Passed | The invited Super Admin signed in successfully, the UI reported `Database connected`, and role-protected planner features loaded. |
| Live CP-SAT roster generation | Passed for scoped roster | December 2026 UrbanWear generated version 2: `OPTIMAL`, 93 saved entries, independent validation passed, and zero critical/error findings. The result remains a draft. |
| All-brand sample roster | Infeasible | The full-company solve correctly reports the combined sample staffing/coverage gaps instead of publishing an invalid schedule. Review brand assignments, availability, and coverage requirements or generate a feasible brand scope. |

Backend checks used the pure-Python SQLAlchemy test environment because Windows application control blocks the native SQLAlchemy extension in the general Python installation. Local Playwright used an isolated temporary SQLite database; hosted CI also passed its PostgreSQL-backed smoke flow. CI does not exercise the live Supabase tenant; the real Super Admin session and scoped production solver were checked separately in the browser above.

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

`.github/workflows/ci.yml` runs the backend checks, frontend type/lint/unit/build checks, and the seeded PostgreSQL-backed Playwright smoke flow for pushes to `main` and pull requests. Application code commit `f1a74d8` passed all three jobs: [GitHub Actions run 47601929576](https://github.com/Suman7998/Smart-Roster-Management-System/actions/runs/47601929576).

## Coverage limits

The current E2E suite is a single manager navigation smoke flow. Automated tests do not yet cover all five user roles end-to-end, the complete approval/publish lifecycle, every date-window solver edge case, or live Supabase Auth. A real Super Admin production session and scoped roster solve have now been verified manually. The all-brand demo scenario remains infeasible and still needs its staffing/configuration gaps resolved before it can produce a valid full-company schedule.
