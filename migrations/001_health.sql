create or replace function public.health_check()
returns integer language sql stable as $$ select 1; $$;

grant execute on function public.health_check() to anon, authenticated;
