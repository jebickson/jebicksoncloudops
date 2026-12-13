-- Optional. Run as the database owner after creating the LOGIN role
-- jebicloudops_backend through an operator-approved database admin workflow.
-- Keep its password in the deployment secret store.
begin;

grant usage on schema public to jebicloudops_backend;

do $$
declare relation text;
begin
  foreach relation in array array[
    'profiles','teams','team_members','projects','repositories','deployments','deployment_logs','containers',
    'clusters','pipelines','pipeline_runs','metrics','environment_variables','database_connections',
    'notifications','audit_logs','integrations','cost_records','security_reports','team_invites'
  ] loop
    execute format('grant select, insert, update, delete on public.%I to jebicloudops_backend', relation);
    execute format('create policy api_service on public.%I for all to jebicloudops_backend
      using (true) with check (true)', relation);
  end loop;
end $$;

commit;
