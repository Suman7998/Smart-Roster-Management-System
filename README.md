# Smart Roster Management System

DataStraw Smart Roster is a full-stack workforce planning system for multi-brand operations teams. It stores operational data in PostgreSQL, authenticates users with Supabase Auth in production, and uses Google OR-Tools CP-SAT to build monthly schedules. Every saved solver result is checked by a separate coverage and conflict validator.

## Current project state

The application has a React/TypeScript frontend, FastAPI API, SQLAlchemy models and Alembic migrations, an OR-Tools CP-SAT scheduler, independent roster validation, Supabase JWT verification, local demo authentication, configuration and operations pages, RBAC, version comparison, CSV/XLSX/PDF exports, and responsive layouts.

The source is pushed to [GitHub](https://github.com/Suman7998/Smart-Roster-Management-System). Frontend commits `890faa8` and `abf613b` passed hosted CI in [run 47608330090](https://github.com/Suman7998/Smart-Roster-Management-System/actions/runs/47608330090). A dedicated Supabase project is active at `https://kmbzujdhxmvwugoyaklx.supabase.co`; its schema, scoped RLS policies, Auth token-hook function, runtime database role, indexes, fictional seed, and first Super Admin profile are installed. The last independently checked security advisor showed no RLS-disabled public tables. The user confirmed completing the final manual Auth security step, but this environment cannot independently read back that setting. The frontend is publicly deployed at [smart-roster-management-system-ten.vercel.app](https://smart-roster-management-system-ten.vercel.app).

The Render API is live at [smart-roster-api-xsch.onrender.com](https://smart-roster-api-xsch.onrender.com). Its `/health` endpoint returns HTTP 200, confirms PostgreSQL connectivity, and reports source revision `189c1a9ae75b`; `/openapi.json` includes roster reoptimization. The invited Super Admin signed in successfully and the production UI reported the database connected. A December 2026 UrbanWear roster generated version 2 with 93 saved assignments, `OPTIMAL` status, and independent validation passed. The company-wide sample solve remains infeasible because its combined staffing and coverage inputs have gaps; the scope picker allows valid work to be generated for feasible brand groups while those inputs are reviewed. Do not use local demo credentials on the public site. Current evidence and limits are in [docs/deployment.md](docs/deployment.md) and [docs/testing.md](docs/testing.md).

## Features

- Organization-scoped employees, pods, brands, processes, shifts, process calendars, assignments, holidays, availability, leave, comp-off, and roster versions.
- Multiple processes per brand, employees shared across brands, process skill eligibility, assignment capacity checks, effective dates, and configurable time zones.
- CP-SAT hard constraints for employee status, skills, assignments, operating calendars, holidays, approved leave, mandatory unavailability, weekly off days, rest periods, shift overlap, and weekly hours.
- Weighted soft costs for preferred off days, preferred shifts, staffing minimization, and workload balance.
- Manager-controlled date-window reoptimization creates a new version, preserves assignments outside the chosen range, accounts for preserved shifts in rest and weekly-hour constraints, and offers a full-month fallback when local changes remain infeasible.
- Independent coverage, eligibility, leave, weekly off, shift overlap, and minimum-rest validation. A roster with unresolved critical or error findings cannot be submitted or published.
- Draft versioning and comparison, manual add/change/remove assignment paths, two-stage approval records, publication checks, audit records, CSV/XLSX/PDF exports, and workload reporting.
- React and TypeScript interface with authenticated routes, server state caching, responsive navigation, editable directories and assignments, coverage/calendar setup, leave and comp-off review, availability and holiday entry, roster generation, an interactive monthly roster calendar, conflict display, version comparison, workload reporting, and notifications.
- Idempotent fictional sample data with 36 employees, 15 brands, four pods, eight processes, several calendar patterns, a single-resource multi-process example, and shared-process brands.

## Architecture

```mermaid
flowchart LR
  Browser[React + TypeScript + Vite] -->|Supabase access token| API[FastAPI]
  Browser -->|Supabase Auth| Auth[Supabase Auth]
  API -->|verify JWT using JWKS| Auth
  API --> ORM[SQLAlchemy 2]
  ORM --> DB[(Supabase PostgreSQL)]
  API --> Solver[OR-Tools CP-SAT]
  Solver --> Draft[Versioned draft]
  Draft --> Validator[Independent validator]
  Validator --> DB
```

## Technology

| Layer | Stack |
| --- | --- |
| Frontend | React, TypeScript, Vite, Tailwind CSS, React Router, TanStack Query, React Hook Form, Zod, Lucide |
| API | Python 3.12+, FastAPI, Pydantic, SQLAlchemy 2, Alembic, Psycopg |
| Optimization | Google OR-Tools CP-SAT |
| Database | PostgreSQL; Supabase is the production target |
| Authentication | Supabase Auth in production; password-hashed local demo login for local development |
| Tests and CI | Pytest, Vitest, React Testing Library, ESLint, Playwright smoke flow, GitHub Actions |
| Hosting configuration | Render API blueprint and Vercel frontend configuration |

## Local setup

1. Copy `.env.example` to `.env` at the repository root and set `LOCAL_AUTH_SECRET` and `SECRET_KEY` to random values.
2. Start PostgreSQL with `docker compose up -d db`.
3. In `backend/`, create a virtual environment and install `requirements.txt`.
4. From `backend/`, run `alembic upgrade head` and `python -m scripts.seed`.
5. Run the API with `uvicorn app.main:app --reload --port 8000`.
6. In `frontend/`, run `npm install` and `npm run dev`.
7. Open `http://localhost:5173` and sign in with the local demo credentials below.

Local demo account: `manager@example.test` / `RosterDemo2026!`. This credential is for local seeded development only. It is not a production account.

The local API uses PostgreSQL; it does not fall back to SQLite. The browser uses the API for operational records. Supabase configuration is required for production authentication.

## Production environment

Set the API environment variables `DATABASE_URL`, `APP_ENV=production`, `AUTH_MODE=supabase`, `SUPABASE_URL`, `FRONTEND_ORIGINS`, and a high-entropy `SECRET_KEY`. Use the Supabase JWT signing keys/JWKS endpoint for asymmetric tokens. Keep the database credential and any Supabase secret keys on the API host. In Vercel set `VITE_API_URL`, `VITE_SUPABASE_URL`, and `VITE_SUPABASE_ANON_KEY`.

The dedicated Supabase project has the schema, [RLS policies](database/rls.sql), trusted organization-claim hook function (enabled in Auth settings), FK indexes, and fictional demo seed. The first production Auth invite has been accepted and the Super Admin session is linked to the demo organization. Production sign-in and a scoped roster solve have been verified; see [docs/deployment.md](docs/deployment.md).

GitHub Actions runs backend compile/tests, frontend type/lint/unit/build checks, and a seeded PostgreSQL-backed Playwright smoke flow for pushes to `main` and pull requests. The workflow at `3d5763f` passed on GitHub Actions; local test results and live deployment checks are recorded separately in [docs/testing.md](docs/testing.md).

## API

FastAPI serves OpenAPI documentation at `/docs` and schema at `/openapi.json`. The main API routes are under `/api`; `/health` checks database connectivity. Current endpoints cover authentication, dashboard metrics, employees, pods, brands, processes, brand-process links, shifts, assignments, coverage requirements, availability, leave, comp-off, holidays, rosters, validation, draft edits, approval transitions, CSV export, notifications, and workload reporting.

## Data model

```mermaid
erDiagram
  ORGANIZATIONS ||--o{ USER_PROFILES : contains
  ORGANIZATIONS ||--o{ EMPLOYEES : employs
  ORGANIZATIONS ||--o{ PODS : groups
  ORGANIZATIONS ||--o{ BRANDS : owns
  ORGANIZATIONS ||--o{ PROCESSES : configures
  PODS ||--o{ EMPLOYEES : contains
  BRANDS ||--o{ BRAND_PROCESSES : offers
  PROCESSES ||--o{ BRAND_PROCESSES : configures
  EMPLOYEES ||--o{ EMPLOYEE_ASSIGNMENTS : assigned
  BRAND_PROCESSES ||--o{ EMPLOYEE_ASSIGNMENTS : staffed_by
  BRAND_PROCESSES ||--o{ COVERAGE_REQUIREMENTS : requires
  EMPLOYEES ||--o{ EMPLOYEE_AVAILABILITY : reports
  EMPLOYEES ||--o{ LEAVE_REQUESTS : requests
  ROSTERS ||--o{ ROSTER_VERSIONS : versions
  ROSTER_VERSIONS ||--o{ ROSTER_ASSIGNMENTS : contains
  EMPLOYEES ||--o{ ROSTER_ASSIGNMENTS : works
  BRAND_PROCESSES ||--o{ ROSTER_ASSIGNMENTS : covers
  SHIFTS ||--o{ ROSTER_ASSIGNMENTS : uses
```

See [docs/database-design.md](docs/database-design.md) for keys, indexes, boundaries, and current schema gaps.

## Scheduling model

For each open brand-process-date-shift requirement, the solver creates binary assignment variables `x[e,b,p,d,s]`. Candidates must be active, assigned for the date, skilled, available, and not on approved leave or a mandatory weekly off. Constraints satisfy staffing minimums, weekly-hour ceilings, non-overlapping shifts, and minimum rest. The objective minimizes unnecessary staffing and balances scheduled workload, preferred offs, and preferred shifts. Solver statuses remain distinct (`OPTIMAL`, `FEASIBLE`, `INFEASIBLE`, `MODEL_INVALID`, `UNKNOWN`).

The validator re-queries database records and checks persisted assignments independently. It reports structured issue types, severity, date, brand/process, deficit counts, and qualified backup suggestions. Calendar precedence and remaining solver limits are documented in [docs/scheduling-engine.md](docs/scheduling-engine.md).

## How I Approached the Problem

1. **How are the relationships modeled?** Organizations own people, pods, brands, processes and shifts. A brand-process association holds its own schedule override. Employees join to those assignments with allocation and effective dates; roster work is stored on immutable versions.
2. **How is a roster generated and checked?** The API builds employee/date/process/shift variables in CP-SAT, solves mandatory staffing and capacity constraints, persists a version, and independently recalculates coverage and conflicts from PostgreSQL.
3. **How are single and multi-resource brands handled?** Both use the same relation and solver model. One person can take multiple processes only when the shifts, weekly hours and rest periods fit. Shared processes can draw from multiple eligible assigned people.
4. **What if the single employee is unavailable?** Availability removes them from solver candidates. The independent validator identifies every resulting process gap and ranks qualified employees; a manager can establish the assignment and save a revised draft before revalidation.
5. **How are conflicting requirements or shortages handled?** The solver distinguishes infeasible and time-limited results. The draft validator names the missing coverage and available recommendations. Approval and publication reject unresolved mandatory findings.
6. **Which parts are automated and which stay human-controlled?** Scheduling, coverage checks and workload calculations are automated. Managers review backups and edits; pod leads and operations managers approve; publication remains an explicit action.
7. **What would change at twice the size?** Move generation to a durable job queue and worker, add partitioning/periodic retention for roster records, use indexed bulk candidate loading, cache configuration snapshots, and run optimization by independent pod or brand components where no cross-resource constraints exist.
8. **What would I improve with one additional week?** Expand authenticated acceptance across all five roles and the full approval/publication lifecycle, exercise more solver edge cases against the production-shaped PostgreSQL schema, and add durable background scheduling jobs with progress reporting for larger organizations.

## Assumptions and current limitations

- Brand and process weekly operating days are the current schedule controls. Date exceptions are modeled; organization-level calendar tables are included but not yet the authoritative resolver for every API path.
- A coverage rule without an explicit shift uses the brand-process default shift. One binary assignment covers one process requirement at a time.
- A roster task runs synchronously with a configurable solver time limit. A durable background worker and progress polling are not installed yet.
- Change-impact revalidation identifies affected draft versions when availability changes, and managers can compare saved versions. Date-window reoptimization is implemented: it creates a new version, preserves assignments outside the selected dates, includes those assignments in rest and weekly-hour constraints, and offers a full-month fallback. The five roster scopes use a filterable assignment table and an interactive monthly calendar with date navigation, shift/status filters, assignment details, and conflict, holiday, leave, and weekly-off indicators. The reports page includes a daily per-brand/process coverage heatmap and employee workload report for a selected month.
- Local demo authentication uses hashed passwords and signed development tokens. Production sign-in uses Supabase Auth. The current Super Admin invitation was accepted and production sign-in was verified. A fresh deployment still needs its first Auth user invited and linked to the organization.
- `database/rls.sql` expects a trusted `organization_id` claim. The project-specific Auth hook is enabled and the first Super Admin profile is linked to the sample organization.
- Live API health, database connectivity, OpenAPI route presence, CORS preflight, Vercel site response, production Super Admin sign-in, company-wide roster generation, and independent validation have been verified. The latest production verification generated a company-wide December 2026 version 6 with `FEASIBLE` solver status and independent validation passed with zero critical findings. The submission email keeps a LinkedIn placeholder rather than inventing a profile URL.

## Documentation

- [Architecture](docs/architecture.md)
- [Database design](docs/database-design.md)
- [Scheduling engine](docs/scheduling-engine.md)
- [Testing](docs/testing.md)
- [Deployment](docs/deployment.md)
- [Assessment approach note](docs/approach-note.md)
- [Demo script](docs/demo-script.md)
- [Submission email draft](docs/submission-email.md)
- [Database setup](database/README.md)
- [UI screenshots](docs/screenshots/README.md)
