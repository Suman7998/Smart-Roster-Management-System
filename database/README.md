# Database setup

The application uses PostgreSQL in production. Point `DATABASE_URL` at the Supabase Postgres pooler (transaction pooler on port 6543 or session pooler on 5432), then run `alembic upgrade head` from `backend/`. Local development uses the Postgres service in the root Docker Compose file; the demo seed command is `python -m scripts.seed` from `backend/`.

`schema.sql` is the PostgreSQL DDL snapshot. `rls.sql` enables organization-scoped Supabase policies for direct Supabase clients. API requests also enforce organization scoping in FastAPI. The backend connection should use a server-only database credential and must never be copied into the frontend.

The sample holiday set is explicitly fictional and is only for demonstrating calendar rules. `seed.sql` provides an idempotent SQL seed for core demo records; `backend/scripts/seed.py` additionally provisions demo user profiles and is the recommended local/demo path.
