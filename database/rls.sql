CREATE SCHEMA IF NOT EXISTS roster_private;
REVOKE ALL ON SCHEMA roster_private FROM PUBLIC, anon;
GRANT USAGE ON SCHEMA roster_private TO authenticated;

-- All browser data reads are organization and role scoped. Operational writes
-- go through the FastAPI service, which applies input validation, authorization,
-- transactions, and audit logging. Never grant client table writes.

CREATE OR REPLACE FUNCTION roster_private.roster_is_org_manager()
RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = ''
AS $$
  SELECT EXISTS (
    SELECT 1 FROM public.user_profiles AS u
    WHERE u.id = (SELECT auth.uid())
      AND u.active
      AND u.organization_id::text = ((SELECT auth.jwt()) ->> 'organization_id')
      AND u.role IN ('super_admin', 'operations_manager')
  );
$$;

CREATE OR REPLACE FUNCTION roster_private.roster_is_org_reader()
RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = ''
AS $$
  SELECT EXISTS (
    SELECT 1 FROM public.user_profiles AS u
    WHERE u.id = (SELECT auth.uid())
      AND u.active
      AND u.organization_id::text = ((SELECT auth.jwt()) ->> 'organization_id')
      AND u.role IN ('super_admin', 'operations_manager', 'read_only_viewer')
  );
$$;

CREATE OR REPLACE FUNCTION roster_private.roster_can_read_employee(target_employee_id uuid)
RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = ''
AS $$
  SELECT EXISTS (
    SELECT 1
    FROM public.user_profiles AS viewer
    JOIN public.employees AS target ON target.id = target_employee_id
    LEFT JOIN public.pods AS target_pod ON target_pod.id = target.pod_id
    WHERE viewer.id = (SELECT auth.uid())
      AND viewer.active
      AND viewer.organization_id = target.organization_id
      AND viewer.organization_id::text = ((SELECT auth.jwt()) ->> 'organization_id')
      AND (
        viewer.role IN ('super_admin', 'operations_manager')
        OR (viewer.role = 'employee' AND viewer.employee_id = target.id)
        OR (viewer.role = 'pod_lead' AND target_pod.lead_employee_id = viewer.employee_id)
      )
  );
$$;

CREATE OR REPLACE FUNCTION roster_private.roster_can_read_brand_process(target_brand_process_id uuid)
RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = ''
AS $$
  SELECT EXISTS (
    SELECT 1
    FROM public.brand_processes AS bp
    JOIN public.brands AS b ON b.id = bp.brand_id
    WHERE bp.id = target_brand_process_id
      AND b.organization_id::text = ((SELECT auth.jwt()) ->> 'organization_id')
      AND (
        roster_private.roster_is_org_reader()
        OR EXISTS (
          SELECT 1 FROM public.employee_assignments AS ea
          WHERE ea.brand_process_id = bp.id
            AND ea.active
            AND roster_private.roster_can_read_employee(ea.employee_id)
        )
      )
  );
$$;

CREATE OR REPLACE FUNCTION roster_private.roster_can_read_roster(target_roster_id uuid)
RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = ''
AS $$
  SELECT EXISTS (
    SELECT 1
    FROM public.rosters AS r
    JOIN public.user_profiles AS viewer ON viewer.id = (SELECT auth.uid())
    WHERE r.id = target_roster_id
      AND viewer.active
      AND r.organization_id = viewer.organization_id
      AND r.organization_id::text = ((SELECT auth.jwt()) ->> 'organization_id')
      AND (
        viewer.role IN ('super_admin', 'operations_manager')
        OR (viewer.role = 'read_only_viewer' AND r.status = 'published')
        OR (
          viewer.role = 'employee'
          AND r.status = 'published'
          AND EXISTS (
            SELECT 1 FROM public.roster_versions AS v
            JOIN public.roster_assignments AS ra ON ra.roster_version_id = v.id
            WHERE v.roster_id = r.id AND ra.employee_id = viewer.employee_id
          )
        )
        OR (
          viewer.role = 'pod_lead'
          AND r.status IN ('pending_approval', 'approved', 'published')
          AND EXISTS (
            SELECT 1 FROM public.roster_versions AS v
            JOIN public.roster_assignments AS ra ON ra.roster_version_id = v.id
            JOIN public.employees AS e ON e.id = ra.employee_id
            JOIN public.pods AS p ON p.id = e.pod_id
            WHERE v.roster_id = r.id AND p.lead_employee_id = viewer.employee_id
          )
        )
      )
  );
$$;

REVOKE ALL ON FUNCTION roster_private.roster_is_org_manager() FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION roster_private.roster_is_org_reader() FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION roster_private.roster_can_read_employee(uuid) FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION roster_private.roster_can_read_brand_process(uuid) FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION roster_private.roster_can_read_roster(uuid) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION roster_private.roster_is_org_manager() TO authenticated;
GRANT EXECUTE ON FUNCTION roster_private.roster_is_org_reader() TO authenticated;
GRANT EXECUTE ON FUNCTION roster_private.roster_can_read_employee(uuid) TO authenticated;
GRANT EXECUTE ON FUNCTION roster_private.roster_can_read_brand_process(uuid) TO authenticated;
GRANT EXECUTE ON FUNCTION roster_private.roster_can_read_roster(uuid) TO authenticated;

-- Supabase clients are read-only. The API's server-only Postgres credential
-- performs writes after enforcing the same role scope and auditing changes.
REVOKE INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER ON ALL TABLES IN SCHEMA public FROM anon, authenticated;
ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER ON TABLES FROM anon, authenticated;

ALTER TABLE public.organizations ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS organization_self ON public.organizations;
DROP POLICY IF EXISTS organization_self_select ON public.organizations;
CREATE POLICY organization_self_select ON public.organizations
  FOR SELECT TO authenticated USING (id::text = ((SELECT auth.jwt()) ->> 'organization_id'));

ALTER TABLE public.user_profiles ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS org_isolation ON public.user_profiles;
DROP POLICY IF EXISTS user_profiles_read ON public.user_profiles;
CREATE POLICY user_profiles_read ON public.user_profiles FOR SELECT TO authenticated
  USING (organization_id::text = ((SELECT auth.jwt()) ->> 'organization_id')
    AND (id = (SELECT auth.uid()) OR roster_private.roster_is_org_manager()));
-- Supabase Auth runs the token hook as its internal service role.
GRANT USAGE ON SCHEMA public TO supabase_auth_admin;
GRANT SELECT ON TABLE public.user_profiles TO supabase_auth_admin;
DROP POLICY IF EXISTS user_profiles_auth_hook_read ON public.user_profiles;
CREATE POLICY user_profiles_auth_hook_read ON public.user_profiles
  FOR SELECT TO supabase_auth_admin USING (true);

ALTER TABLE public.employees ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS org_isolation ON public.employees;
DROP POLICY IF EXISTS employees_read ON public.employees;
CREATE POLICY employees_read ON public.employees FOR SELECT TO authenticated
  USING (roster_private.roster_can_read_employee(id));

ALTER TABLE public.pods ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS org_isolation ON public.pods;
DROP POLICY IF EXISTS pods_read ON public.pods;
CREATE POLICY pods_read ON public.pods FOR SELECT TO authenticated
  USING (
    organization_id::text = ((SELECT auth.jwt()) ->> 'organization_id')
    AND (
      roster_private.roster_is_org_reader()
      OR EXISTS (
        SELECT 1 FROM public.user_profiles AS viewer
        WHERE viewer.id = (SELECT auth.uid()) AND viewer.active
          AND ((viewer.role = 'pod_lead' AND lead_employee_id = viewer.employee_id)
            OR (viewer.role = 'employee' AND EXISTS (
              SELECT 1 FROM public.employees AS member
              WHERE member.id = viewer.employee_id AND member.pod_id = pods.id
            )))
      )
    )
  );

ALTER TABLE public.brands ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS org_isolation ON public.brands;
DROP POLICY IF EXISTS brands_read ON public.brands;
CREATE POLICY brands_read ON public.brands FOR SELECT TO authenticated
  USING (organization_id::text = ((SELECT auth.jwt()) ->> 'organization_id')
    AND (roster_private.roster_is_org_reader() OR EXISTS (
      SELECT 1 FROM public.brand_processes AS bp
      WHERE bp.brand_id = brands.id AND roster_private.roster_can_read_brand_process(bp.id)
    )));

ALTER TABLE public.processes ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS org_isolation ON public.processes;
DROP POLICY IF EXISTS processes_read ON public.processes;
CREATE POLICY processes_read ON public.processes FOR SELECT TO authenticated
  USING (organization_id::text = ((SELECT auth.jwt()) ->> 'organization_id')
    AND (roster_private.roster_is_org_reader() OR EXISTS (
      SELECT 1 FROM public.brand_processes AS bp
      WHERE bp.process_id = processes.id AND roster_private.roster_can_read_brand_process(bp.id)
    )));

ALTER TABLE public.shifts ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS org_isolation ON public.shifts;
DROP POLICY IF EXISTS shifts_read ON public.shifts;
CREATE POLICY shifts_read ON public.shifts FOR SELECT TO authenticated
  USING (organization_id::text = ((SELECT auth.jwt()) ->> 'organization_id'));

ALTER TABLE public.operating_calendars ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS org_isolation ON public.operating_calendars;
DROP POLICY IF EXISTS operating_calendars_read ON public.operating_calendars;
CREATE POLICY operating_calendars_read ON public.operating_calendars FOR SELECT TO authenticated
  USING (organization_id::text = ((SELECT auth.jwt()) ->> 'organization_id'));

ALTER TABLE public.operating_calendar_rules ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS operating_calendar_rule_org ON public.operating_calendar_rules;
DROP POLICY IF EXISTS operating_calendar_rules_read ON public.operating_calendar_rules;
CREATE POLICY operating_calendar_rules_read ON public.operating_calendar_rules FOR SELECT TO authenticated
  USING (EXISTS (SELECT 1 FROM public.operating_calendars AS c
    WHERE c.id = calendar_id AND c.organization_id::text = ((SELECT auth.jwt()) ->> 'organization_id')));

ALTER TABLE public.public_holidays ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS org_isolation ON public.public_holidays;
DROP POLICY IF EXISTS public_holidays_read ON public.public_holidays;
CREATE POLICY public_holidays_read ON public.public_holidays FOR SELECT TO authenticated
  USING (organization_id::text = ((SELECT auth.jwt()) ->> 'organization_id'));

ALTER TABLE public.brand_processes ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS brand_process_org ON public.brand_processes;
DROP POLICY IF EXISTS brand_processes_read ON public.brand_processes;
CREATE POLICY brand_processes_read ON public.brand_processes FOR SELECT TO authenticated
  USING (roster_private.roster_can_read_brand_process(id));

ALTER TABLE public.employee_assignments ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS employee_assignment_org ON public.employee_assignments;
DROP POLICY IF EXISTS employee_assignments_read ON public.employee_assignments;
CREATE POLICY employee_assignments_read ON public.employee_assignments FOR SELECT TO authenticated
  USING ((roster_private.roster_is_org_reader() OR roster_private.roster_can_read_employee(employee_id))
    AND roster_private.roster_can_read_brand_process(brand_process_id));

ALTER TABLE public.coverage_requirements ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS coverage_requirement_org ON public.coverage_requirements;
DROP POLICY IF EXISTS coverage_requirements_read ON public.coverage_requirements;
CREATE POLICY coverage_requirements_read ON public.coverage_requirements FOR SELECT TO authenticated
  USING (roster_private.roster_can_read_brand_process(brand_process_id));

ALTER TABLE public.coverage_requirement_exceptions ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS coverage_exception_org ON public.coverage_requirement_exceptions;
DROP POLICY IF EXISTS coverage_exceptions_read ON public.coverage_requirement_exceptions;
CREATE POLICY coverage_exceptions_read ON public.coverage_requirement_exceptions FOR SELECT TO authenticated
  USING (roster_private.roster_can_read_brand_process(brand_process_id));

ALTER TABLE public.employee_availability ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS employee_availability_org ON public.employee_availability;
DROP POLICY IF EXISTS employee_availability_read ON public.employee_availability;
CREATE POLICY employee_availability_read ON public.employee_availability FOR SELECT TO authenticated
  USING (roster_private.roster_can_read_employee(employee_id));

ALTER TABLE public.leave_requests ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS leave_request_org ON public.leave_requests;
DROP POLICY IF EXISTS leave_requests_read ON public.leave_requests;
CREATE POLICY leave_requests_read ON public.leave_requests FOR SELECT TO authenticated
  USING (roster_private.roster_can_read_employee(employee_id));

ALTER TABLE public.comp_off_requests ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS comp_off_org ON public.comp_off_requests;
DROP POLICY IF EXISTS comp_off_requests_read ON public.comp_off_requests;
CREATE POLICY comp_off_requests_read ON public.comp_off_requests FOR SELECT TO authenticated
  USING (roster_private.roster_can_read_employee(employee_id));

ALTER TABLE public.rosters ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS org_isolation ON public.rosters;
DROP POLICY IF EXISTS rosters_read ON public.rosters;
CREATE POLICY rosters_read ON public.rosters FOR SELECT TO authenticated
  USING (roster_private.roster_can_read_roster(id));

ALTER TABLE public.roster_versions ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS roster_version_org ON public.roster_versions;
DROP POLICY IF EXISTS roster_versions_read ON public.roster_versions;
CREATE POLICY roster_versions_read ON public.roster_versions FOR SELECT TO authenticated
  USING (roster_private.roster_can_read_roster(roster_id));

ALTER TABLE public.roster_assignments ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS roster_assignment_org ON public.roster_assignments;
DROP POLICY IF EXISTS roster_assignments_read ON public.roster_assignments;
CREATE POLICY roster_assignments_read ON public.roster_assignments FOR SELECT TO authenticated
  USING ((roster_private.roster_is_org_reader() OR roster_private.roster_can_read_employee(employee_id)) AND EXISTS (
    SELECT 1 FROM public.roster_versions AS v
    WHERE v.id = roster_version_id AND roster_private.roster_can_read_roster(v.roster_id)
  ));

ALTER TABLE public.roster_approvals ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS roster_approval_org ON public.roster_approvals;
DROP POLICY IF EXISTS roster_approvals_read ON public.roster_approvals;
CREATE POLICY roster_approvals_read ON public.roster_approvals FOR SELECT TO authenticated
  USING (roster_private.roster_is_org_manager() OR EXISTS (
    SELECT 1 FROM public.roster_versions AS v
    WHERE v.id = roster_version_id AND roster_private.roster_can_read_roster(v.roster_id)
      AND EXISTS (SELECT 1 FROM public.user_profiles AS u WHERE u.id = (SELECT auth.uid()) AND u.role = 'pod_lead')
  ));

ALTER TABLE public.notifications ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS org_isolation ON public.notifications;
DROP POLICY IF EXISTS notifications_read ON public.notifications;
CREATE POLICY notifications_read ON public.notifications FOR SELECT TO authenticated
  USING (organization_id::text = ((SELECT auth.jwt()) ->> 'organization_id')
    AND (user_id IS NULL OR user_id = (SELECT auth.uid())));

ALTER TABLE public.audit_logs ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS org_isolation ON public.audit_logs;
DROP POLICY IF EXISTS audit_logs_read ON public.audit_logs;
CREATE POLICY audit_logs_read ON public.audit_logs FOR SELECT TO authenticated
  USING (organization_id::text = ((SELECT auth.jwt()) ->> 'organization_id')
    AND roster_private.roster_is_org_manager());

ALTER TABLE public.scheduling_jobs ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS scheduling_jobs_read ON public.scheduling_jobs;
CREATE POLICY scheduling_jobs_read ON public.scheduling_jobs FOR SELECT TO authenticated
  USING (organization_id::text = ((SELECT auth.jwt()) ->> 'organization_id')
    AND requested_by = (SELECT auth.uid())
    AND roster_private.roster_is_org_manager());
GRANT SELECT ON TABLE public.scheduling_jobs TO authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.scheduling_jobs TO roster_api;

-- Remove the earlier public-schema helpers so they cannot be called through
-- PostgREST RPC. Policies use the non-exposed roster_private schema instead.
DROP FUNCTION IF EXISTS public.roster_can_read_brand_process(uuid);
DROP FUNCTION IF EXISTS public.roster_can_read_employee(uuid);
DROP FUNCTION IF EXISTS public.roster_can_read_roster(uuid);
DROP FUNCTION IF EXISTS public.roster_is_org_manager();
DROP FUNCTION IF EXISTS public.roster_is_org_reader();
