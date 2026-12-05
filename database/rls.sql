-- Apply after the schema migration. Client JWTs should get organization_id from
-- a trusted access-token hook that reads the matching user_profiles row.
-- The API separately enforces organization scope on every endpoint.

ALTER TABLE public.organizations ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS organization_self ON public.organizations;
CREATE POLICY organization_self ON public.organizations USING (
  id::text = ((SELECT auth.jwt()) ->> 'organization_id')
) WITH CHECK (
  id::text = ((SELECT auth.jwt()) ->> 'organization_id')
);

-- Auth needs to read the matching profile while minting the token. Scope this
-- exception to Supabase's internal Auth role; browser roles retain org isolation.
GRANT USAGE ON SCHEMA public TO supabase_auth_admin;
GRANT SELECT ON TABLE public.user_profiles TO supabase_auth_admin;
DROP POLICY IF EXISTS user_profiles_auth_hook_read ON public.user_profiles;
CREATE POLICY user_profiles_auth_hook_read ON public.user_profiles
  FOR SELECT TO supabase_auth_admin USING (true);

DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY[
    'user_profiles','employees','pods','brands','processes','shifts','operating_calendars',
    'public_holidays','rosters','notifications','audit_logs'
  ] LOOP
    EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('DROP POLICY IF EXISTS org_isolation ON public.%I', t);
    EXECUTE format(
      'CREATE POLICY org_isolation ON public.%I USING (organization_id::text = ((SELECT auth.jwt()) ->> ''organization_id'')) WITH CHECK (organization_id::text = ((SELECT auth.jwt()) ->> ''organization_id''))',
      t
    );
  END LOOP;
END $$;

ALTER TABLE public.leave_requests ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS leave_request_org ON public.leave_requests;
CREATE POLICY leave_request_org ON public.leave_requests USING (
  EXISTS (SELECT 1 FROM public.employees e WHERE e.id = employee_id AND e.organization_id::text = ((SELECT auth.jwt()) ->> 'organization_id'))
) WITH CHECK (
  EXISTS (SELECT 1 FROM public.employees e WHERE e.id = employee_id AND e.organization_id::text = ((SELECT auth.jwt()) ->> 'organization_id'))
);

ALTER TABLE public.comp_off_requests ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS comp_off_org ON public.comp_off_requests;
CREATE POLICY comp_off_org ON public.comp_off_requests USING (
  EXISTS (SELECT 1 FROM public.employees e WHERE e.id = employee_id AND e.organization_id::text = ((SELECT auth.jwt()) ->> 'organization_id'))
) WITH CHECK (
  EXISTS (SELECT 1 FROM public.employees e WHERE e.id = employee_id AND e.organization_id::text = ((SELECT auth.jwt()) ->> 'organization_id'))
);

ALTER TABLE public.roster_versions ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS roster_version_org ON public.roster_versions;
CREATE POLICY roster_version_org ON public.roster_versions USING (
  EXISTS (SELECT 1 FROM public.rosters r WHERE r.id = roster_id AND r.organization_id::text = ((SELECT auth.jwt()) ->> 'organization_id'))
);

ALTER TABLE public.roster_assignments ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS roster_assignment_org ON public.roster_assignments;
CREATE POLICY roster_assignment_org ON public.roster_assignments USING (
  EXISTS (SELECT 1 FROM public.roster_versions v JOIN public.rosters r ON r.id = v.roster_id WHERE v.id = roster_version_id AND r.organization_id::text = ((SELECT auth.jwt()) ->> 'organization_id'))
);

ALTER TABLE public.roster_approvals ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS roster_approval_org ON public.roster_approvals;
CREATE POLICY roster_approval_org ON public.roster_approvals USING (
  EXISTS (SELECT 1 FROM public.roster_versions v JOIN public.rosters r ON r.id = v.roster_id WHERE v.id = roster_version_id AND r.organization_id::text = ((SELECT auth.jwt()) ->> 'organization_id'))
);

-- Child tables inherit organization scope through their parent.
ALTER TABLE public.brand_processes ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.employee_assignments ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.coverage_requirements ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.coverage_requirement_exceptions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.employee_availability ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.operating_calendar_rules ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS employee_availability_org ON public.employee_availability;
CREATE POLICY employee_availability_org ON public.employee_availability USING (
  EXISTS (SELECT 1 FROM public.employees e WHERE e.id = employee_id AND e.organization_id::text = ((SELECT auth.jwt()) ->> 'organization_id'))
) WITH CHECK (
  EXISTS (SELECT 1 FROM public.employees e WHERE e.id = employee_id AND e.organization_id::text = ((SELECT auth.jwt()) ->> 'organization_id'))
);

DROP POLICY IF EXISTS brand_process_org ON public.brand_processes;
CREATE POLICY brand_process_org ON public.brand_processes USING (
  EXISTS (SELECT 1 FROM public.brands b WHERE b.id = brand_id AND b.organization_id::text = ((SELECT auth.jwt()) ->> 'organization_id'))
) WITH CHECK (
  EXISTS (SELECT 1 FROM public.brands b WHERE b.id = brand_id AND b.organization_id::text = ((SELECT auth.jwt()) ->> 'organization_id'))
);

DROP POLICY IF EXISTS employee_assignment_org ON public.employee_assignments;
CREATE POLICY employee_assignment_org ON public.employee_assignments USING (
  EXISTS (SELECT 1 FROM public.employees e WHERE e.id = employee_id AND e.organization_id::text = ((SELECT auth.jwt()) ->> 'organization_id'))
) WITH CHECK (
  EXISTS (SELECT 1 FROM public.employees e WHERE e.id = employee_id AND e.organization_id::text = ((SELECT auth.jwt()) ->> 'organization_id'))
);

DROP POLICY IF EXISTS coverage_requirement_org ON public.coverage_requirements;
CREATE POLICY coverage_requirement_org ON public.coverage_requirements USING (
  EXISTS (SELECT 1 FROM public.brand_processes bp JOIN public.brands b ON b.id = bp.brand_id WHERE bp.id = brand_process_id AND b.organization_id::text = ((SELECT auth.jwt()) ->> 'organization_id'))
) WITH CHECK (
  EXISTS (SELECT 1 FROM public.brand_processes bp JOIN public.brands b ON b.id = bp.brand_id WHERE bp.id = brand_process_id AND b.organization_id::text = ((SELECT auth.jwt()) ->> 'organization_id'))
);

DROP POLICY IF EXISTS coverage_exception_org ON public.coverage_requirement_exceptions;
CREATE POLICY coverage_exception_org ON public.coverage_requirement_exceptions USING (
  EXISTS (SELECT 1 FROM public.brand_processes bp JOIN public.brands b ON b.id = bp.brand_id WHERE bp.id = brand_process_id AND b.organization_id::text = ((SELECT auth.jwt()) ->> 'organization_id'))
) WITH CHECK (
  EXISTS (SELECT 1 FROM public.brand_processes bp JOIN public.brands b ON b.id = bp.brand_id WHERE bp.id = brand_process_id AND b.organization_id::text = ((SELECT auth.jwt()) ->> 'organization_id'))
);

DROP POLICY IF EXISTS operating_calendar_rule_org ON public.operating_calendar_rules;
CREATE POLICY operating_calendar_rule_org ON public.operating_calendar_rules USING (
  EXISTS (SELECT 1 FROM public.operating_calendars c WHERE c.id = calendar_id AND c.organization_id::text = ((SELECT auth.jwt()) ->> 'organization_id'))
) WITH CHECK (
  EXISTS (SELECT 1 FROM public.operating_calendars c WHERE c.id = calendar_id AND c.organization_id::text = ((SELECT auth.jwt()) ->> 'organization_id'))
);
