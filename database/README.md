# Database setup

The application uses PostgreSQL in production. Point `DATABASE_URL` at the Supabase Postgres connection (use the session pooler for this persistent API host), then run `alembic upgrade head` from `backend/`. The initial Alembic migration recognizes the already-created SQL snapshot and adopts its complete table set; migration `0002` then installs missing FK indexes. Local development uses the Postgres service in the root Docker Compose file; the demo seed command is `python -m scripts.seed` from `backend/`.

`schema.sql` is the PostgreSQL DDL snapshot. `rls.sql` enables organization-scoped Supabase policies for direct Supabase clients. `auth_hook.sql` installs the trusted organization and role claims function. API requests also enforce organization scoping in FastAPI. The backend connection should use a server-only database credential and must never be copied into the frontend.

The sample holiday set is explicitly fictional and is only for demonstrating calendar rules. `seed.sql` provides an idempotent SQL seed for core demo records; `backend/scripts/seed.py` additionally provisions demo user profiles and is the recommended local/demo path.
