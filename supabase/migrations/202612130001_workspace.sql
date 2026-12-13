begin;

create table public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  display_name varchar(100) not null,
  preferences json not null default '{"theme":"dark","notifications":true}'
);
create table public.teams (
  id uuid primary key default gen_random_uuid(),
  name varchar(100) not null
);
create table public.team_members (
  id uuid primary key default gen_random_uuid(),
  team_id uuid not null references public.teams on delete cascade,
  user_id uuid not null references public.profiles on delete cascade,
  role varchar(20) not null check (role in ('owner','admin','developer','viewer')),
  unique (team_id, user_id)
);
create index team_members_user on public.team_members (user_id);
create table public.projects (
  id uuid primary key default gen_random_uuid(),
  team_id uuid not null references public.teams on delete cascade,
  name varchar(100) not null,
  description text not null default '',
  repository_url varchar(250) not null default '',
  framework varchar(30) not null,
  branch varchar(100) not null,
  build_command varchar(250) not null default '',
  start_command varchar(250) not null default '',
  environment varchar(20) not null check (environment in ('production','staging')),
  unique (id, team_id)
);
create table public.deployments (
  id uuid primary key default gen_random_uuid(),
  team_id uuid not null references public.teams on delete cascade,
  project_id uuid not null,
  name varchar(100) not null,
  environment varchar(20) not null check (environment in ('production','staging')),
  status varchar(30) not null check (status in ('success','failed','building')),
  source varchar(20) not null check (source in ('demo','render')),
  revision varchar(100) not null,
  url varchar(500) not null default '',
  provider_id varchar(100) not null default '',
  duration_seconds varchar(20) not null default '',
  foreign key (project_id, team_id) references public.projects (id, team_id) on delete cascade,
  unique (id, team_id)
);
create index deployments_project_idx on public.deployments(project_id);
create table public.deployment_logs (
  id uuid primary key default gen_random_uuid(),
  team_id uuid not null references public.teams on delete cascade,
  deployment_id uuid,
  severity varchar(15) not null check (severity in ('info','warning','error')),
  message text not null,
  source varchar(100) not null,
  foreign key (deployment_id, team_id) references public.deployments (id, team_id) on delete cascade
);
create index deployment_logs_deployment_idx on public.deployment_logs(deployment_id);
create table public.environment_variables (
  id uuid primary key default gen_random_uuid(),
  team_id uuid not null references public.teams on delete cascade,
  project_id uuid not null,
  name varchar(100) not null,
  environment varchar(20) not null check (environment in ('production','staging')),
  ciphertext text not null,
  foreign key (project_id, team_id) references public.projects (id, team_id) on delete cascade,
  unique (project_id, environment, name)
);
create table public.database_connections (
  id uuid primary key default gen_random_uuid(),
  team_id uuid not null references public.teams on delete cascade,
  name varchar(100) not null,
  host varchar(250) not null,
  status varchar(20) not null,
  ciphertext text not null default ''
);
create table public.notifications (
  id uuid primary key default gen_random_uuid(),
  team_id uuid not null references public.teams on delete cascade,
  user_id uuid not null references public.profiles on delete cascade,
  message text not null,
  severity varchar(15) not null check (severity in ('info','warning','error')),
  read boolean not null default false
);
create index notifications_user on public.notifications(user_id);
create table public.audit_logs (
  id uuid primary key default gen_random_uuid(),
  team_id uuid not null references public.teams on delete cascade,
  actor_id uuid not null references public.profiles on delete cascade,
  action varchar(60) not null,
  resource varchar(100) not null
);
create table public.integrations (
  id uuid primary key default gen_random_uuid(),
  team_id uuid not null references public.teams on delete cascade,
  user_id uuid not null references public.profiles on delete cascade,
  provider varchar(25) not null,
  ciphertext text not null,
  unique (team_id, user_id, provider)
);
create table public.team_invites (
  id uuid primary key default gen_random_uuid(),
  team_id uuid not null references public.teams on delete cascade,
  email varchar(250) not null,
  role varchar(20) not null check (role in ('admin','developer','viewer')),
  token_hash varchar(64) not null unique,
  expires_at timestamptz not null
);

do $$
declare relation text;
begin
  foreach relation in array array[
    'repositories','containers','clusters','pipelines','pipeline_runs','metrics','cost_records','security_reports'
  ] loop
    execute format('create table public.%I (
       id uuid primary key default gen_random_uuid(),
       team_id uuid not null references public.teams on delete cascade,
       name varchar(100) not null,
       data json not null
    )', relation);
  end loop;
end $$;

create function public.touch_updated_at() returns trigger
language plpgsql set search_path = '' as $$
begin
  new.updated_at := now();
  return new;
end $$;

do $$
declare relation text;
begin
  foreach relation in array array[
    'profiles','teams','team_members','projects','repositories','deployments','deployment_logs','containers',
    'clusters','pipelines','pipeline_runs','metrics','environment_variables','database_connections',
    'notifications','audit_logs','integrations','cost_records','security_reports','team_invites'
  ] loop
    execute format('alter table public.%I add column created_at timestamptz not null default now(),
      add column updated_at timestamptz not null default now(), enable row level security', relation);
    execute format('create trigger touch_updated_at before update on public.%I for each row
      execute function public.touch_updated_at()', relation);
    execute format('revoke all on table public.%I from public, anon, authenticated', relation);
    if relation not in ('teams', 'profiles') then
      execute format('create index on public.%I (team_id, created_at desc)', relation);
    end if;
  end loop;
end $$;

create function public.workspace_role(workspace_id uuid) returns text
language sql stable security definer set search_path = '' as $$
  select role::text from public.team_members where team_id = workspace_id and user_id = auth.uid();
$$;
revoke all on function public.workspace_role(uuid) from public, anon;
grant execute on function public.workspace_role(uuid) to authenticated;

grant select on public.profiles, public.teams, public.team_members, public.projects, public.repositories,
  public.deployments, public.deployment_logs, public.containers, public.clusters, public.pipelines,
  public.pipeline_runs, public.metrics, public.notifications, public.audit_logs, public.cost_records,
  public.security_reports to authenticated;
create policy profile_read on public.profiles for select to authenticated using (id = (select auth.uid()));
create policy team_read on public.teams for select to authenticated using (public.workspace_role(id) is not null);
create policy notification_read on public.notifications for select to authenticated
  using (user_id = (select auth.uid()) and public.workspace_role(team_id) is not null);
create policy audit_read on public.audit_logs for select to authenticated
  using (public.workspace_role(team_id) in ('owner', 'admin'));
do $$
declare relation text;
begin
  foreach relation in array array[
    'team_members','projects','repositories','deployments','deployment_logs','containers','clusters',
    'pipelines','pipeline_runs','metrics','cost_records','security_reports'
  ] loop
    execute format('create policy member_read on public.%I for select to authenticated
      using (public.workspace_role(team_id) is not null)', relation);
  end loop;
end $$;

commit;
