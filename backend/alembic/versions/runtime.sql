-- Can also be run independently when the runtime role is created after Alembic.
do $$
declare relation text;
begin
  if not exists (select 1 from pg_roles where rolname = 'jebicloudops_runtime') then
    return;
  end if;
  grant usage on schema public to jebicloudops_runtime;
  foreach relation in array array[
    'users','auth_sessions','refresh_tokens','password_reset_tokens','email_verification_tokens',
    'profiles','teams','team_members','team_invites','projects','repositories','deployments','deployment_logs',
    'containers','clusters','pipelines','pipeline_runs','metrics','environment_variables','database_connections',
    'notifications','audit_logs','integrations','cost_records','security_reports'
  ] loop
    execute format('grant select, insert on public.%I to jebicloudops_runtime', relation);
    if relation <> 'audit_logs' then
      execute format('grant update, delete on public.%I to jebicloudops_runtime', relation);
    end if;
  end loop;
end $$;
