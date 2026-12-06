# Testing and verification

## Latest local run

| Check | Result | Scope |
| --- | --- | --- |
| Python `compileall` | Passed | Backend and seed modules compile. |
| Backend Pytest | Passed: 13 tests | API, access scoping, roster version compare/edit, date-window reoptimization request/fallback behavior, validation, calendar exceptions, and seed behavior against isolated SQLite. |
| Alembic and seed | Passed | Fresh temporary SQLite database migrated to head and seeded with 36 employees, 15 brands, 4 pods, and 8 processes. |
| TypeScript typecheck | Passed | `npm run typecheck`. |
| ESLint | Passed | `npm run lint`. |
| Vitest | Passed: 4 tests | Unauthenticated route, roster calendar day detail/navigation, and date-window reoptimization submission behavior. |
| Vite production build | Passed | `npm run build`; current local bundle built successfully. |
| Playwright E2E | Passed: 1 flow | Manager login, dashboard, employee directory, comp-off workflow, and roster-calendar screen against a temporary seeded SQLite database. |
| Supabase schema/RLS | Applied | Dedicated project has schema, seed, RLS, Auth hook, dedicated API role, and Alembic marker. Security advisor reports no RLS-disabled public tables; leaked-password protection remains disabled. |
| Live frontend deployment | Passed | Vercel production deployment `dpl_MMVUvU2RvK5sTMbnuKsUUWsSncAK` for source `8a4c302` is `READY`; the primary URL and JavaScript bundle return HTTP 200. The bundle includes date-window reoptimization. |
| Render API deployment / health | Passed | Render deployment `dep-dcabs53m8hqs73atjjvg` is `LIVE`. `/health` returned `{"status":"ok","database":"connected","environment":"production"}`; `/openapi.json` includes the date-window reoptimization endpoint. |
| Production CORS/API routing | Passed | An OPTIONS preflight from the production Vercel origin returned HTTP 200 and the expected `Access-Control-Allow-Origin`. |
| Hosted GitHub Actions CI | Passed | [Run 47598855885](https://github.com/Suman7998/Smart-Roster-Management-System/actions/runs/47598855885) completed successfully for commit `3d5763fd67b53300194a4d9fecd2d451081f41aa`; backend, frontend and PostgreSQL-backed Playwright jobs passed. |
| Production Supabase login/API | Pending account action | The first Super Admin Auth invitation was issued and its profile linked to the seeded organization. The recipient must accept the invitation and set a password; authenticated routes have not been verified with a real session. |
| Live CP-SAT roster generation | Not verified in production | Existing tests cover API request and fallback behavior, but no live production solver run has been performed. The production acceptance flow requires the Super Admin invitation to be accepted first. |

Backend checks used the pure-Python SQLAlchemy test environment because Windows application control blocks the native SQLAlchemy extension in the general Python installation. Playwright used an isolated temporary SQLite database. These results do not substitute for a live PostgreSQL API/auth/solver check.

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

`.github/workflows/ci.yml` runs the backend checks, frontend type/lint/unit/build checks, and the seeded PostgreSQL-backed Playwright smoke flow for pushes to `main` and pull requests. The hosted run on commit `3d5763fd67b53300194a4d9fecd2d451081f41aa` passed: [GitHub Actions run 47598855885](https://github.com/Suman7998/Smart-Roster-Management-System/actions/runs/47598855885).

## Coverage limits

The current E2E suite is a single local manager navigation smoke flow. Automated tests do not yet cover a real CP-SAT solve (including the new date-window solver constraints), all five user roles end-to-end, the complete approval/publish lifecycle, or live Supabase Auth. The deployed PostgreSQL-backed API health and route availability are verified, but authenticated database-backed workflows and a production roster solve remain unverified until the invited manager completes account setup.
