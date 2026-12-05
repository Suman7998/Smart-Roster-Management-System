-- Run after schema creation. Select this function as Supabase's Custom Access Token Hook.
CREATE OR REPLACE FUNCTION public.custom_access_token_hook(event jsonb)
RETURNS jsonb
LANGUAGE plpgsql
STABLE
SECURITY INVOKER
SET search_path = ''
AS $$
DECLARE
  organization_id text;
  profile_role text;
  claims jsonb;
BEGIN
  SELECT p.organization_id::text, p.role
  INTO organization_id, profile_role
  FROM public.user_profiles AS p
  WHERE p.id = (event ->> 'user_id')::uuid
    AND p.active = true;

  claims := COALESCE(event -> 'claims', '{}'::jsonb);
  IF organization_id IS NOT NULL THEN
    claims := jsonb_set(claims, '{organization_id}', to_jsonb(organization_id), true);
    claims := jsonb_set(claims, '{user_role}', to_jsonb(profile_role), true);
  END IF;
  RETURN jsonb_set(event, '{claims}', claims, true);
END;
$$;

REVOKE ALL ON FUNCTION public.custom_access_token_hook(jsonb) FROM PUBLIC;
REVOKE ALL ON FUNCTION public.custom_access_token_hook(jsonb) FROM anon, authenticated;
GRANT USAGE ON SCHEMA public TO supabase_auth_admin;
GRANT SELECT ON TABLE public.user_profiles TO supabase_auth_admin;
GRANT EXECUTE ON FUNCTION public.custom_access_token_hook(jsonb) TO supabase_auth_admin;
DROP POLICY IF EXISTS user_profiles_auth_hook_read ON public.user_profiles;
CREATE POLICY user_profiles_auth_hook_read ON public.user_profiles
  FOR SELECT TO supabase_auth_admin USING (true);
