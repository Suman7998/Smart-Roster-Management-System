# Deployment

## Current state

The GitHub repository is [Suman7998/Smart-Roster-Management-System](https://github.com/Suman7998/Smart-Roster-Management-System). A dedicated Supabase project is active in Mumbai (`ap-south-1`) at `https://kmbzujdhxmvwugoyaklx.supabase.co`. Its schema, organization RLS policies, trusted Auth hook function and permissions, FK indexes, and fictional demo seed are applied and verified; the Supabase security advisor is clear. The project estimate was confirmed at $0/month. The Auth hook still needs to be selected in Supabase Auth settings. The existing Supabase project `CIL` and Vercel project `cyberpulse-ai` were not reused. No app-specific Vercel project or Render service has been deployed, and the app has no public URL.

The API still needs the Supabase Postgres connection string configured as a Render secret. A production user must be created in Supabase Auth and mapped to the existing demo organization through `user_profiles`. The frontend needs Vercel environment variables for its API URL and Supabase publishable key. No private database credential has been added to the repository. Render is set to its free web plan to avoid provisioning an unconfirmed recurring charge; that plan may sleep when idle and has limited resources.

## Supabase

1. The project schema and seed are already applied. Select `public.custom_access_token_hook` as the Custom Access Token Hook in [Supabase Auth Hooks](https://supabase.com/dashboard/project/kmbzujdhxmvwugoyaklx/auth/hooks).
2. In the Supabase Dashboard **Connect** dialog, copy the Postgres session-pooler string and enter it only as the Render service's `DATABASE_URL`. If the database password is unknown, reset it through Database Settings; never paste it into Git or the browser frontend.
3. Set `SUPABASE_URL=https://kmbzujdhxmvwugoyaklx.supabase.co` and `AUTH_MODE=supabase` on the API service. Token verification uses the project's JWKS endpoint.
4. The Render build runs Alembic. The initial migration verifies and adopts the existing full Supabase schema, then the index migration runs; it fails closed if an existing schema is incomplete.
5. Create a Supabase Auth user, then set `user_profiles.id` to that Auth user UUID and associate the user with the seeded organization. Assign a manager role only to the intended manager account.
6. In Supabase Auth URL settings, add the deployed Vercel URL and password-reset redirect.

## Render API

Use `backend/render.yaml` as the Render Blueprint file. It sets `backend/` as the service root, starts on the free plan, and runs Alembic before startup. Configure `DATABASE_URL` and `FRONTEND_ORIGINS`; set `SUPABASE_URL` to the public project URL. Keep local login disabled with `AUTH_MODE=supabase`. The API verifies Supabase asymmetric signing keys through its JWKS endpoint; do not set a legacy JWT secret. Confirm `/health`, OpenAPI, and authenticated API calls after deployment. Free instances can spin down while idle, so their first request may be delayed.

## Vercel frontend

Set the Vercel project's Root Directory to `frontend/`; its `vercel.json` builds the Vite app and rewrites client routes. Set `VITE_API_URL=https://<actual-api-host>/api`, `VITE_SUPABASE_URL`, and the Supabase publishable key in `VITE_SUPABASE_ANON_KEY`. Add the Vercel domain to API CORS and Supabase Auth redirect settings. The publishable key is designed for browser use; never add a service role or database secret to Vercel's `VITE_` variables.

## Verification before sharing

Run migrations and the seed, sign in through Supabase, create and inspect a monthly draft, validate a gap, change availability, compare versions, export the roster, and verify publication rejects unresolved hard violations. Record the actual URLs only after testing them in a real browser.

## Troubleshooting

- `database unavailable`: inspect `DATABASE_URL`, pooler mode, IP/network allow-list, and Render logs.
- `401` after Supabase login: confirm issuer URL, active signing keys/JWKS reachability, and matching `user_profiles.id`.
- `403`: verify the server-side profile role and organization scope.
- RLS returns no rows: verify the trusted organization JWT claim and policies; do not grant public access as a workaround.
- `INFEASIBLE`: review coverage, skills, assignments, leave, weekly offs, shift rest, and weekly capacity in the validator output.
