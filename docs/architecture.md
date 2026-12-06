# Architecture

## Runtime boundaries

The React application obtains a Supabase access token (production) or local development token (local demo). It sends that token to FastAPI. The API verifies the signature, resolves a server-side profile, and scopes every operational query to the profile organization. SQLAlchemy persists all operational rows in PostgreSQL. The CP-SAT service writes a new version and the independent validator evaluates that version from persisted rows.

```mermaid
flowchart TB
  UI[React UI / TanStack Query] --> Auth[Supabase Auth]
  UI --> API[FastAPI + role checks]
  API --> SQL[SQLAlchemy 2]
  SQL --> PG[(Supabase PostgreSQL)]
  API --> CP[CP-SAT model]
  CP --> RV[Draft roster version]
  RV --> V[Independent validation]
  V --> PG
```

## Request flow

1. Authentication establishes a signed token. Expired or already-used invite links are shown as expired; the user can sign in or request a password reset from the login screen.
2. `current_user` verifies the token and resolves an active `user_profiles` row.
3. Write handlers check the role and organization ownership.
4. Pydantic validates the request; database constraints protect unique and referential integrity.
5. Roster generation and date-window reoptimization create durable `scheduling_jobs` rows and return immediately. The API process claims queued jobs, updates their stage, forms a monthly CP-SAT problem, records the result and commits a version. The UI polls job state and can reopen successful drafts after a refresh.
6. The separate validator reads that version from PostgreSQL. The submit and publish transitions run validation again.

## Deployment shape

- Vercel: static Vite bundle and browser environment values.
- Render: Python API service with `/health` health check.
- Supabase: PostgreSQL and Auth.
- Local development: PostgreSQL service from Compose and local signed demo tokens.

Jobs survive page navigation and API restarts, and startup requeues jobs left running by an interrupted process. A single API process executes jobs sequentially; a broker or transactional distributed worker-claiming design is needed before running multiple API replicas. The Render free instance may sleep when idle, and persistent job records do not by themselves guarantee uninterrupted execution during a platform shutdown.
