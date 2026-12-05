# Deployment

## Live resources and verified state

| Component | Resource | State |
| --- | --- | --- |
| Source | [GitHub repository](https://github.com/Suman7998/Smart-Roster-Management-System) | Latest changes pushed to `main` at `de17366` (`feat: add scoped roster reoptimization`). |
| Database and Auth | [Supabase project](https://supabase.com/dashboard/project/kmbzujdhxmvwugoyaklx) (`ap-south-1`, Mumbai) | Active. Schema, migrations, RLS, demo seed and `public.custom_access_token_hook` are installed. Hook is enabled. Security advisor reported no findings. |
| Frontend | [Live Vercel site](https://smart-roster-management-system-ten.vercel.app) | Last successful production deployment for `b299807` is `READY` and returns HTTP 200. It does not yet contain pushed code `de17366`. |
| API | [Render API](https://smart-roster-api-xsch.onrender.com) | Latest recorded deployment for `b299807` failed during Alembic startup because `DATABASE_URL` is blank; SQLAlchemy could not parse the connection URL. |

The dedicated Supabase project was confirmed at $0/month. The Render service is on its free plan. The public frontend must not be treated as an operational production app until the API database connection is configured and a production Auth user is provisioned.

## Supabase Auth settings

The project Auth hook is enabled as **Customize Access Token (JWT) Claims** using `public.custom_access_token_hook`. Auth URL configuration is saved:

- Site URL: `https://smart-roster-management-system-ten.vercel.app`
- Redirects: the site root and `/login?recovery=1` on that domain.

The SQL schema, RLS policies, organization claim hook function, foreign-key indexes and fictional demo seed are already applied. The existing sample organization ID is `7090cc0d-f64d-4d2c-aa42-ce7af28ee034`.

### Connect Render to Supabase

1. Open the [Render service settings](https://dashboard.render.com/web/srv-dca4m76k1f9s738p1o60).
2. In Supabase's **Connect** dialog, copy the PostgreSQL **session pooler** URI. If the database password is unknown, reset it in Supabase Database Settings before copying the URI.
3. Save the full URI as Render's `DATABASE_URL` secret. Enter it directly in Render; do not put the password in this repository, Vercel, or chat.
4. Confirm `SUPABASE_URL=https://kmbzujdhxmvwugoyaklx.supabase.co`, `AUTH_MODE=supabase`, `SECRET_KEY`, and `FRONTEND_ORIGINS` remain set in Render. Add the Vercel origin to `FRONTEND_ORIGINS` if it is absent.
5. Saving the database URI triggers a deployment. The build runs Alembic; the initial migration adopts the already provisioned schema and the index migration verifies required indexes. Confirm `/health` returns `{"status":"ok","database":"connected"}` and `/docs` loads.

`DATABASE_URL` is the one required production value not available to the deployment agent. Render's environment variable is present but empty, which is why the service currently fails health checks.

### Create the first production user

Create an email/password account in Supabase **Authentication → Users**. Then run this SQL in the Supabase SQL Editor, replacing the placeholder with that account's email. This maps that Auth UUID to the existing organization as the initial super admin; do not reuse the local demo password.

```sql
insert into public.user_profiles
  (id, organization_id, email, full_name, role, employee_id, password_hash, active)
select u.id,
       '7090cc0d-f64d-4d2c-aa42-ce7af28ee034'::uuid,
       u.email,
       coalesce(nullif(u.raw_user_meta_data->>'full_name', ''), u.email),
       'super_admin', null, null, true
from auth.users u
where lower(u.email) = lower('<AUTH_USER_EMAIL>')
on conflict (id) do update set
  organization_id = excluded.organization_id,
  email = excluded.email,
  full_name = excluded.full_name,
  role = 'super_admin',
  active = true;
```

Then sign in through the public site and verify `/api/auth/me`, dashboard data, directories, roster generation, validation, exports and approval actions. No production Auth user exists yet, so those live workflows have not been exercised.

## Render API

Render service: `smart-roster-api-xsch.onrender.com` (`srv-dca4m76k1f9s738p1o60`), workspace `Suman`, branch `main`, root directory `backend`, free instance, automatic deploy on push. Configuration is in `backend/render.yaml`. Keep `AUTH_MODE=supabase`; local demo login is for development only. Do not set a legacy JWT secret: API verification uses Supabase JWKS.

After `DATABASE_URL` is saved, check:

- `https://smart-roster-api-xsch.onrender.com/health`
- `https://smart-roster-api-xsch.onrender.com/docs`
- Authenticated requests with a real Supabase session.

The free service may sleep when idle and has limited CPU/memory. The roster-generation endpoint currently solves synchronously, so larger production workloads may require a paid persistent worker plan and queue.

## Vercel frontend

Vercel project `smart-roster-management-system` serves the [public site](https://smart-roster-management-system-ten.vercel.app). Its root is `frontend/`, with `frontend/vercel.json` handling the Vite build and client routes. Production settings must contain:

- `VITE_API_URL=https://smart-roster-api-xsch.onrender.com/api`
- `VITE_SUPABASE_URL=https://kmbzujdhxmvwugoyaklx.supabase.co`
- `VITE_SUPABASE_ANON_KEY` set to the Supabase publishable/anon key.

Only the publishable key belongs in the browser. Never put the database URI, Supabase service-role key, or backend `SECRET_KEY` in a `VITE_` variable. Redeploy after pushing the latest frontend source, then verify the loaded JavaScript bundle corresponds to that deployment.

## Local setup

See the local steps in [README](../README.md). Local development uses PostgreSQL and local demo authentication; production uses Supabase Auth. Do not aim automated tests at the production tenant.

## Troubleshooting

- `database unavailable`: check Render `DATABASE_URL`, session-pooler URI format, password, and Render logs.
- `401` after Supabase login: check the Supabase issuer/JWKS, enabled token hook, Auth session and matching `user_profiles.id`.
- `403`: check the profile's active state, role and organization claim.
- RLS returns no rows: verify that the trusted `organization_id` claim and policies are present; do not grant public access as a workaround.
- `INFEASIBLE`: inspect coverage requirements, skills, effective assignments, leave, availability, weekly offs, rest and weekly capacity in the validator output.
