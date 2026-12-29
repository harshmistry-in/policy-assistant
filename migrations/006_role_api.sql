-- 004 defines the private function. PostgREST needs a public entry point.
create or replace function public.change_user_role(p_user_id uuid, p_role text)
returns jsonb language sql security invoker set search_path = '' as $$
    select private.change_user_role(p_user_id, p_role);
$$;

revoke execute on function private.change_user_role(uuid, text) from public, anon;
revoke execute on function public.change_user_role(uuid, text) from public, anon;
grant execute on function private.change_user_role(uuid, text) to authenticated;
grant execute on function public.change_user_role(uuid, text) to authenticated;
notify pgrst, 'reload schema';
