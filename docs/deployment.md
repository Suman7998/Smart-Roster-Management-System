# Deployment

## Live resources and verified state

| Component | Resource | State |
| --- | --- | --- |
| Source | [GitHub repository](https://github.com/Suman7998/Smart-Roster-Management-System) | Latest application code is `f1a74d8` (`feat: report backend revision in health check`). [Hosted CI run 47601929576](https://github.com/Suman7998/Smart-Roster-Management-System/actions/runs/47601929576) passed all three jobs. |
| Database and Auth | [Supabase project](https://supabase.com/dashboard/project/kmbzujdhxmvwugoyaklx) (`ap-south-1`, Mumbai) | Active. Schema, RLS, demo seed, `roster_api` runtime role and `public.custom_access_token_hook` are installed. Hook is enabled; the last verified security advisor had no RLS-disabled public tables. The user confirmed the final manual Auth security action, but this session cannot read the Supabase billing/Auth setting back. |
| Frontend | [Live Vercel site](https://smart-roster-management-system-ten.vercel.app) | HTTP 200. Vercel reports the deployment for `f1a74d8` completed successfully: [deployment details](https://vercel.com/suman7998s-projects/smart-roster-management-system/EyZJN332RNifRbPHV52XdNeqLxP8). |
| API | [Render API](https://smart-roster-api-xsch.onrender.com) | HTTP 200 and PostgreSQL connected. Its `/health` response still lacks the `revision` field added in `f1a74d8`, so the latest backend deployment is not yet confirmed live. See the Render deployment step below. |

The dedicated Supabase project was confirmed at $0/month and the Render service is on its free plan. The first Super Admin invitation was issued and its Auth identity linked to the sample organization. A production sign-in has not been exercised with a real session. Leaked-password protection requires Supabase Pro or above, which starts at $25/month for the organization before usage and taxes; the project was last independently observed on Free with the protection disabled. The user later confirmed the manual security action, but this session has no Supabase admin connection to verify the final billing and setting state. See [Supabase Auth password security](https://supabase.com/docs/guides/auth/password-security) and [current plan pricing](https://supabase.com/pricing).

## Supabase Auth settings

The project Auth hook is enabled as **Customize Access Token (JWT) Claims** using `public.custom_access_token_hook`. Auth URL configuration is saved:

- Site URL: `https://smart-roster-management-system-ten.vercel.app`
- Redirects: the site root and `/login?recovery=1` on that domain.

The SQL schema, RLS policies, organization claim hook function, foreign-key indexes and fictional demo seed are already applied. The existing sample organization ID is `7090cc0d-f64d-4d2c-aa42-ce7af28ee034`.

### Production database login

Render connects through Supabase's IPv4 session pooler at `aws-0-ap-south-1.pooler.supabase.com`. Its `DATABASE_URL` is stored as a Render secret and is not in this repository. Render uses a dedicated `roster_api` database login rather than the Supabase owner password. It can read, insert, update and delete application tables, read only the `id`, `email` and `deleted_at` columns of `auth.users`, and cannot create public objects or truncate tables. The role has `BYPASSRLS` because the API performs authorization after verifying Supabase JWTs; keep this credential server-side and never expose it to Vercel or the browser.

The deployed database already had the complete schema and foreign-key indexes. Its Alembic version table is stamped at `0002_fk_indexes`, so Render's build-time `alembic upgrade head` check is a no-op. The runtime role cannot run schema DDL. Apply future database migrations through Supabase before deploying application code that depends on them.

### Create the first production user

For this deployment, the Super Admin invitation has already been issued and the account is linked to the sample organization. The recipient must accept the invitation and set a password before signing in. For a fresh environment, create or invite the chosen manager in Supabase **Authentication → Users**, then run this SQL in the Supabase SQL Editor, replacing the placeholder with that account's email. It maps the Auth UUID to the existing organization as the initial super admin; do not reuse the local demo password.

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

Then sign in through the public site and verify `/api/auth/me`, dashboard data, directories, roster generation, validation, exports and approval actions. Authenticated workflows still need a real production session for acceptance testing; no password is stored in this repository or this report.

## Render API

Render service: `smart-roster-api-xsch.onrender.com` (`srv-dca4m76k1f9s738p1o60`), workspace `Suman`, branch `main`, root directory `backend`, free instance, automatic deploy on push. Configuration is in `backend/render.yaml`. Keep `AUTH_MODE=supabase`; local demo login is for development only. Do not set a legacy JWT secret: API verification uses Supabase JWKS.

Production verification returned HTTP 200 from `/health` and `/openapi.json`; the API reports a connected database and includes `/api/rosters/{roster_id}/reoptimize`. A CORS preflight from the production Vercel origin succeeded. The current health response does not include `revision`, even though source commit `f1a74d8` adds it. The Render API key is unavailable in this environment (the Render management API returned 401), so trigger **Manual Deploy → Deploy latest commit** for `main` in the approved `Suman` workspace. Once the new health response appears, match its `revision` value to the currently deployed commit (at least `f1a74d82305d`) before treating the scoped-validator fix as live.

Check:

- `https://smart-roster-api-xsch.onrender.com/health`
- `https://smart-roster-api-xsch.onrender.com/docs`
- Authenticated requests with a real Supabase session.

The free service may sleep when idle and has limited CPU/memory. The roster-generation endpoint currently solves synchronously, so larger production workloads may require a paid persistent worker plan and queue.

## Vercel frontend

Vercel project `smart-roster-management-system` serves the [public site](https://smart-roster-management-system-ten.vercel.app). Its root is `frontend/`, with `frontend/vercel.json` handling the Vite build and client routes. Production settings contain:

- `VITE_API_URL=https://smart-roster-api-xsch.onrender.com/api`
- `VITE_SUPABASE_URL=https://kmbzujdhxmvwugoyaklx.supabase.co`
- `VITE_SUPABASE_ANON_KEY` set to the Supabase publishable/anon key.

Only the publishable key belongs in the browser. Never put the database URI, Supabase service-role key, or backend `SECRET_KEY` in a `VITE_` variable. Vercel is connected to `Suman7998/Smart-Roster-Management-System`; a push to `main` produced a successful deployment for `f1a74d8` and the public alias returns HTTP 200.

## Local setup

See the local steps in [README](../README.md). Local development uses PostgreSQL and local demo authentication; production uses Supabase Auth. Do not aim automated tests at the production tenant.

## Troubleshooting

- `database unavailable`: check Render `DATABASE_URL`, session-pooler URI format, password, and Render logs.
- `401` after Supabase login: check the Supabase issuer/JWKS, enabled token hook, Auth session and matching `user_profiles.id`.
- `403`: check the profile's active state, role and organization claim.
- RLS returns no rows: verify that the trusted `organization_id` claim and policies are present; do not grant public access as a workaround.
- `INFEASIBLE`: inspect coverage requirements, skills, effective assignments, leave, availability, weekly offs, rest and weekly capacity in the validator output.
