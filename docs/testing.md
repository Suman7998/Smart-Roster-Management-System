# Testing and verification

## Automated coverage included

- Python source compilation checks for API, model, seed, scheduler, and validation modules.
- A Vitest/React Testing Library unauthenticated-route test, with Playwright excluded from Vitest discovery.
- A Playwright manager sign-in, dashboard, and employee-directory smoke flow, with screenshots saved under `docs/screenshots/`.
- Seven Pytest cases covering shift duration, calendar exceptions, validation gaps/recommendations, API auth/dashboard/leave/comp-off behavior, and seed idempotency/scale.
- Vite scripts for production build, typecheck, and Vitest.

## Verification run in this workspace

| Check | Result | Evidence / limitation |
| --- | --- | --- |
| Python `compileall` | Passed | Backend and seed sources compile. |
| Backend pytest | Passed | 7 tests pass against isolated in-memory SQLite. A pure-Python SQLAlchemy source fallback was needed on this Windows host because application control blocked its installed native extension. |
| TypeScript typecheck | Passed | `tsc --noEmit`. |
| Vitest | Passed | 1 frontend test passes. |
| Vite production bundle | Passed | Production bundle builds using the WebAssembly Rollup/esbuild packages. |
| ESLint | Passed | `npm run lint`. |
| Dependency checks | Passed | `npm audit --omit=dev` found 0 vulnerabilities; Python `pip check` found no broken requirements. |
| OR-Tools runtime / CP-SAT solve | Not run | Windows application control blocks the native solver dependencies; a real solve has not been exercised here. |
| PostgreSQL migration, SQL seed, and API integration | Not run | Docker daemon is unavailable and no production Supabase project is selected. API tests use SQLite, not PostgreSQL. |
| Playwright browser E2E | Passed locally | Chromium smoke flow signs in, loads the dashboard, reads 36 seeded employees, and opens the comp-off screen using isolated SQLite. The PostgreSQL-backed CI version is configured but not run from this workspace. |
| Deployment | Not run | The GitHub source repository is connected and pushed, but no app-specific Supabase database/auth project, Vercel project, or Render service has been configured. |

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

The local end-to-end check used a temporary SQLite database for the login/dashboard/directory flow; it does not replace PostgreSQL integration. For PostgreSQL browser checks, start a disposable service, run the migration and seed first, and install Chromium with `npx playwright install chromium`. Never point automated tests at a production tenant.
