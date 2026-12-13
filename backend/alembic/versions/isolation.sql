create or replace function public.jebi_touch_updated_at() returns trigger
language plpgsql set search_path = '' as $$
begin
  new.updated_at := now();
  return new;
end $$;

do $$
declare
  relation text;
  policy_name text;
  old_role text;
  scoped text[] := array[
    'projects','repositories','deployments','deployment_logs','containers','clusters','pipelines','pipeline_runs',
    'metrics','environment_variables','database_connections','notifications','audit_logs','integrations',
    'cost_records','security_reports'
  ];
  core text[] := array[
    'users','auth_sessions','refresh_tokens','password_reset_tokens','email_verification_tokens',
    'profiles','teams','team_members','team_invites'
  ];
begin
  foreach relation in array (core || scoped) loop
    execute format('alter table public.%I add column if not exists created_at timestamptz not null default now(),
      add column if not exists updated_at timestamptz not null default now()', relation);
    execute format('drop trigger if exists touch_updated_at on public.%I', relation);
    execute format('drop trigger if exists jebi_touch_updated_at on public.%I', relation);
    execute format('create trigger jebi_touch_updated_at before update on public.%I for each row
      execute function public.jebi_touch_updated_at()', relation);

    foreach policy_name in array array[
      'profile_read','team_read','notification_read','audit_read','member_read','api_service',
      'jebi_workspace','jebi_workspace_scope'
    ] loop
      execute format('drop policy if exists %I on public.%I', policy_name, relation);
    end loop;
    execute format('revoke all on table public.%I from public', relation);
    foreach old_role in array array['anon','authenticated','service_role','jebicloudops_backend'] loop
      if exists (select 1 from pg_roles where rolname = old_role) then
        execute format('revoke all on table public.%I from %I', relation, old_role);
      end if;
    end loop;
    if relation = any(scoped) then
      execute format('alter table public.%I enable row level security', relation);
      execute format('create policy jebi_workspace_scope on public.%I as restrictive for all
         using (team_id = nullif(current_setting(''jebicloudops.team_id'', true), '''')::uuid)
         with check (team_id = nullif(current_setting(''jebicloudops.team_id'', true), '''')::uuid)', relation);
      execute format('create policy jebi_workspace on public.%I for all using (true) with check (true)', relation);
    else
      execute format('alter table public.%I disable row level security', relation);
    end if;
    if relation = any(scoped) or relation in ('team_members', 'team_invites') then
      execute format('create index if not exists %I on public.%I (team_id, created_at desc)',
        relation || '_team_created_idx', relation);
    end if;
  end loop;
end $$;
