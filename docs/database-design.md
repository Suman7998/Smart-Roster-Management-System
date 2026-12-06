# Database design

The schema uses UUID primary keys and PostgreSQL foreign keys. Organization rows own core resources. Employee/brand/process many-to-many assignments are normalized through `employee_assignments` and `brand_processes`. Roster assignments are versioned so publication history remains addressable. Each version stores its selected brand and pod scope in the validation JSON metadata; the validator checks the same workload the solver generated without requiring a production schema change. The initial Alembic migration adopts a complete pre-created SQL schema and fails closed if an existing schema is missing model tables.

| Entity group | Tables |
| --- | --- |
| Organization and identity | `organizations`, `user_profiles`, `pods`, `employees` |
| Operational catalog | `brands`, `processes`, `brand_processes`, `shifts` |
| Resource and capacity | `employee_assignments`, `employee_availability`, `weekly_off_days` (currently stored on employee), `coverage_requirements` |
| Calendar and leave | `operating_calendars`, `operating_calendar_rules`, `public_holidays`, `coverage_requirement_exceptions`, `leave_requests`, `comp_off_requests` |
| Roster lifecycle | `rosters`, `roster_versions`, `roster_assignments`, `roster_approvals` |
| Governance | `audit_logs`, `notifications`, `organization.settings` |

Indexes cover organization and status, pod membership, roster/version/date, employee and assignment references, and holiday/availability dates, including all foreign keys flagged during the Supabase advisor review. Unique constraints prevent duplicate organization codes, repeated brand-process links, duplicate effective assignments, duplicate roster versions, and duplicate version assignments.

## Migration and seed

Alembic creates the model metadata using the initial migration. Apply it with `alembic upgrade head`. The seed is idempotent and uses fictional names and a clearly labeled fictional holiday calendar. Re-run it with `python -m scripts.seed`.

## Security

The API uses an organization profile to constrain every query. `database/rls.sql` supplies an additional Supabase policy layer using an organization JWT claim. Apply it after schema migration and provision the claim only through a trusted Auth hook.

## Follow-up normalization work

The initial schema keeps skill codes and weekday arrays as JSON to keep the solver input compact. The assessment's long-term normalized design should replace these fields with `employee_skills`, `process_required_skills`, and `weekly_off_rules` tables and add a dedicated roster-entry/day-status table. The first migration does not yet include those join tables.
