# Smart Roster Management System

DataStraw Smart Roster is a full-stack workforce planning system for multi-brand operations teams. It stores operational data in PostgreSQL, authenticates users with Supabase Auth in production, and uses Google OR-Tools CP-SAT to build monthly schedules. Every saved solver result is checked by a separate coverage and conflict validator.

## Current project state

The application includes FastAPI endpoints, SQLAlchemy 2 models and Alembic migration, PostgreSQL and Python demo seeds, a CP-SAT scheduling service, independent validation, Supabase JWT verification, local demo login, and responsive React pages backed by API calls. TypeScript checking, lint, the frontend unit test and production bundle, Python compilation, eight backend unit/API/seed tests, and a Playwright smoke flow pass in this workspace.

The source is pushed to [GitHub](https://github.com/Suman7998/Smart-Roster-Management-System). A dedicated Supabase project is active at `https://kmbzujdhxmvwugoyaklx.supabase.co`; its schema, RLS policies, Auth token-hook function, FK indexes, and fictional demo seed are applied. Supabase security checks are clear. The API and frontend are not deployed yet, and production sign-in is not verified with a provisioned user. Backend tests pass against isolated SQLite. A live CP-SAT solve, PostgreSQL-backed API/browser checks, and public deployment remain unverified. Windows application control blocks the native OR-Tools runtime. See [docs/testing.md](docs/testing.md) and [docs/deployment.md](docs/deployment.md) for exact verification state and remaining setup.

## Features

- Organization-scoped employees, pods, brands, processes, shifts, process calendars, assignments, holidays, availability, leave, comp-off, and roster versions.
- Multiple processes per brand, employees shared across brands, process skill eligibility, assignment capacity checks, effective dates, and configurable time zones.
- CP-SAT hard constraints for employee status, skills, assignments, operating calendars, holidays, approved leave, mandatory unavailability, weekly off days, rest periods, shift overlap, and weekly hours.
- Weighted soft costs for preferred off days, preferred shifts, staffing minimization, and workload balance.
- Independent coverage, eligibility, leave, weekly off, shift overlap, and minimum-rest validation. A roster with unresolved critical or error findings cannot be submitted or published.
- Draft versioning, a manual add/remove assignment path, two-stage approval records, publication checks, audit records, CSV/XLSX/PDF exports, and workload reporting.
- React and TypeScript interface with authenticated routes, server state caching, responsive navigation, directories, leave review, availability and holiday entry, roster generation, conflict display, workload reporting, and notifications.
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
| Tests | Pytest, Vitest, React Testing Library, ESLint, Playwright smoke flow |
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

The dedicated Supabase project already has the schema, [RLS policies](database/rls.sql), trusted organization-claim hook function, FK indexes, and fictional demo seed. Select the hook in Supabase Auth settings, create a production user profile, and verify auth, API, optimizer, and exports after deployment. See [docs/deployment.md](docs/deployment.md).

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
8. **What would be improved with one more week?** Expand PostgreSQL-backed regression tests, finish calendar/shift CRUD and roster views, add incremental reoptimization and recommendation assignment flow, and run a production deployment rehearsal with the actual Supabase project.

## Assumptions and current limitations

- Brand and process weekly operating days are the current schedule controls. Date exceptions are modeled; organization-level calendar tables are included but not yet the authoritative resolver for every API path.
- A coverage rule without an explicit shift uses the brand-process default shift. One binary assignment covers one process requirement at a time.
- A roster task runs synchronously with a configurable solver time limit. A durable background worker and progress polling are not installed yet.
- The UI covers the primary workflows. Full edit/deactivate screens for all directories, calendar and coverage-policy configuration pages, incremental reoptimization, and pod/brand/process-specific roster calendar views remain incomplete.
- Local demo authentication uses hashed passwords and signed development tokens. Production sign-in is configured to use Supabase Auth, but no production user profile has been provisioned and sign-in has not been tested.
- `database/rls.sql` expects a trusted `organization_id` claim. The project-specific Auth hook function and RLS grants are installed; it still must be selected in Auth settings, and a production profile must be provisioned.
- No public application URL exists yet. The GitHub repository and local screenshots are available; the submission email keeps a LinkedIn placeholder rather than inventing a profile URL. Deployment values are intentionally blank rather than fabricated.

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
