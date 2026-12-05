# Deployment

## Current state

Render and Vercel configuration files are prepared. Source is pushed to [Suman7998/Smart-Roster-Management-System](https://github.com/Suman7998/Smart-Roster-Management-System). The connected Supabase account contains an existing project named `CIL`, and the Vercel account contains an existing project named `cyberpulse-ai`; neither was selected for this application. No app-specific Supabase database/auth project, Vercel project, or Render service has been configured. The app has not been deployed, and no production database/auth connection is claimed.

Before creating a Supabase project, choose the target organization and confirm its quoted recurring cost. The connected account currently exposes an existing organization; project creation will wait until the organization and cost are confirmed. After that, service-specific environment variables can be set without reusing credentials from other projects.

## Supabase

1. After selecting an organization and confirming its quoted cost, create a dedicated Supabase project for this app and copy the Postgres connection string from its pooler settings.
2. Set the server-only Render variable `DATABASE_URL` to the pooled connection string. Use a database password that is stored only in Render.
3. Set `SUPABASE_URL` and `AUTH_MODE=supabase` on the API service.
4. Create user profiles tied to Supabase Auth user UUIDs and provision an organization claim with a trusted JWT hook.
5. Run Alembic migrations, load the fictional demo seed through a secure server-side connection, and apply `database/rls.sql` after checking policy behavior against the project's role grants.
6. In Supabase Auth settings, add the deployed Vercel URL and password-reset redirect.

## Render API

Use `backend/render.yaml` as a starting Blueprint. Configure `DATABASE_URL`, `SUPABASE_URL`, a restricted `FRONTEND_ORIGINS` list, and the production `SECRET_KEY`. Keep local login disabled by setting `AUTH_MODE=supabase`. Confirm `/health`, OpenAPI and authenticated API calls after deployment.

## Vercel frontend

Deploy the `frontend/` directory. Set `VITE_API_URL=https://<actual-api-host>/api`, `VITE_SUPABASE_URL`, and `VITE_SUPABASE_ANON_KEY`. Add the Vercel domain to API CORS and Supabase Auth redirect settings.

## Verification before sharing

Run migrations and the seed, sign in through Supabase, create and inspect a monthly draft, validate a gap, change availability, compare versions, export the roster, and verify publication rejects unresolved hard violations. Record the actual URLs only after testing them in a real browser.

## Troubleshooting

- `database unavailable`: inspect `DATABASE_URL`, pooler mode, IP/network allow-list, and Render logs.
- `401` after Supabase login: confirm issuer URL, active signing keys/JWKS reachability, and matching `user_profiles.id`.
- `403`: verify the server-side profile role and organization scope.
- RLS returns no rows: verify the trusted organization JWT claim and policies; do not grant public access as a workaround.
- `INFEASIBLE`: review coverage, skills, assignments, leave, weekly offs, shift rest, and weekly capacity in the validator output.
