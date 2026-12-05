# Testing and verification

## Automated coverage included

- Python source compilation checks for API, model, seed, scheduler, and validation modules.
- A Vitest/React Testing Library unauthenticated-route test, with Playwright excluded from Vitest discovery.
- A Playwright manager sign-in, dashboard, and employee-directory smoke flow, with screenshots saved under `docs/screenshots/`.
- Eight Pytest cases covering shift duration, calendar exceptions, validation gaps/recommendations, API auth/dashboard/leave/comp-off/roster detail behavior, and seed idempotency/scale.
- Vite scripts for production build, typecheck, and Vitest.

## Verification run in this workspace

| Check | Result | Evidence / limitation |
| --- | --- | --- |
| Python `compileall` | Passed | Backend and seed sources compile. |
| Backend pytest | Passed | 8 tests pass against isolated in-memory SQLite. A pure-Python SQLAlchemy source fallback was needed on this Windows host because application control blocked its installed native extension. |
| Alembic migration adoption | Passed | Verified both a fresh SQLite database and an existing complete schema; the existing schema is adopted without recreating tables, then the FK index migration runs. |
| TypeScript typecheck | Passed | `tsc --noEmit`. |
| Vitest | Passed | 1 frontend test passes. |
| Vite production bundle | Passed | Production bundle builds using the WebAssembly Rollup/esbuild packages. |
| ESLint | Passed | `npm run lint`. |
| Dependency checks | Passed | `npm audit --omit=dev` found 0 vulnerabilities; Python `pip check` found no broken requirements. |
| OR-Tools runtime / CP-SAT solve | Not run | Windows application control blocks the native solver dependencies; a real solve has not been exercised here. |
| PostgreSQL migration and SQL seed | Passed | Applied through Supabase to the dedicated Mumbai project. Verified 1 organization, 36 employees, 4 pods, 15 brands, 8 processes, 22 assignments, and 4 fictional holidays. |
| PostgreSQL API integration | Not run against production | No API host or database connection secret has been configured. Unit/API tests use isolated SQLite. GitHub CI also verifies Alembic against a disposable PostgreSQL service. |
| Playwright browser E2E | Passed locally | Chromium smoke flow signs in, loads the dashboard, reads 36 seeded employees, and opens the comp-off screen using isolated SQLite. GitHub CI runs the same browser smoke path with a disposable PostgreSQL database. |
| Deployment | Not run | GitHub source and Supabase schema/seed are configured. App-specific Vercel and Render services and a production auth user are not configured. |

The checks that ran successfully used:

```powershell
cd backend
python -m compileall app scripts
python -m pytest
alembic upgrade head
python -m scripts.seed
```

```powershell
cd frontend
npm ci
npm run typecheck
npm run lint
npm test
npm run build
npm run test:e2e
```

On this Windows host, backend validation uses vendored pure-Python SQLAlchemy because application control blocks the installed native extension. The local end-to-end check used an isolated SQLite database and seed. Each GitHub push also runs migrations against disposable PostgreSQL and runs Playwright against that test database. Never point automated tests at a production tenant.
