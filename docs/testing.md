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
| Supabase schema/RLS | Applied | Dedicated project has the schema, seed, RLS and Auth hook; Supabase security advisor returned no findings. |
| Live frontend deployment | Last successful | Vercel production commit `b299807` is `READY`; the primary URL returns HTTP 200. Pushed code `de17366` is not deployed yet. |
| Render API deployment / health | Not passing | Latest recorded deployment `b299807` failed during Alembic startup because `DATABASE_URL` is blank; `/health` and `/docs` remain unavailable. |
| Production Supabase login/API | Not tested | No production Auth user/profile exists and Render cannot connect to PostgreSQL yet. |
| Live CP-SAT roster generation | Not tested | Local Windows application control prevents loading the native OR-Tools runtime; Playwright smoke flow does not generate a roster. |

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

## Coverage limits

The current E2E suite is a single manager navigation smoke flow. Automated tests do not yet cover a real CP-SAT solve (including the new date-window solver constraints), all five user roles end-to-end, the complete approval/publish lifecycle, PostgreSQL-backed API behavior in the deployed Render service, or live Supabase Auth. Deploy the latest source and configure Render's database URI before recording those as verified.
