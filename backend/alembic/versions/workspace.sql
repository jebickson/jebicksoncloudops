create table if not exists public.profiles (
  id uuid primary key,
  display_name varchar(100) not null,
  preferences json not null default '{"theme":"dark","notifications":true}'
);
create table if not exists public.teams (
  id uuid primary key default gen_random_uuid(),
  name varchar(100) not null
);
create table if not exists public.team_members (
  id uuid primary key default gen_random_uuid(),
  team_id uuid not null references public.teams on delete cascade,
  user_id uuid not null references public.profiles on delete cascade,
  role varchar(20) not null check (role in ('owner','admin','developer','viewer')),
  unique (team_id, user_id)
);
create index if not exists team_members_user on public.team_members (user_id);
create table if not exists public.projects (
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
create table if not exists public.deployments (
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
create index if not exists deployments_project_idx on public.deployments(project_id);
create table if not exists public.deployment_logs (
  id uuid primary key default gen_random_uuid(),
  team_id uuid not null references public.teams on delete cascade,
  deployment_id uuid,
  severity varchar(15) not null check (severity in ('info','warning','error')),
  message text not null,
  source varchar(100) not null,
  foreign key (deployment_id, team_id) references public.deployments (id, team_id) on delete cascade
);
create index if not exists deployment_logs_deployment_idx on public.deployment_logs(deployment_id);
create table if not exists public.environment_variables (
  id uuid primary key default gen_random_uuid(),
  team_id uuid not null references public.teams on delete cascade,
  project_id uuid not null,
  name varchar(100) not null,
  environment varchar(20) not null check (environment in ('production','staging')),
  ciphertext text not null,
  foreign key (project_id, team_id) references public.projects (id, team_id) on delete cascade,
  unique (project_id, environment, name)
);
create table if not exists public.database_connections (
  id uuid primary key default gen_random_uuid(),
  team_id uuid not null references public.teams on delete cascade,
  name varchar(100) not null,
  host varchar(250) not null,
  status varchar(20) not null,
  ciphertext text not null default ''
);
create table if not exists public.notifications (
  id uuid primary key default gen_random_uuid(),
  team_id uuid not null references public.teams on delete cascade,
  user_id uuid not null references public.profiles on delete cascade,
  message text not null,
  severity varchar(15) not null check (severity in ('info','warning','error')),
  read boolean not null default false
);
create index if not exists notifications_user on public.notifications(user_id);
create table if not exists public.audit_logs (
  id uuid primary key default gen_random_uuid(),
  team_id uuid not null references public.teams on delete cascade,
  actor_id uuid not null references public.profiles on delete cascade,
  action varchar(60) not null,
  resource varchar(100) not null
);
create table if not exists public.integrations (
  id uuid primary key default gen_random_uuid(),
  team_id uuid not null references public.teams on delete cascade,
  user_id uuid not null references public.profiles on delete cascade,
  provider varchar(25) not null,
  ciphertext text not null,
  unique (team_id, user_id, provider)
);
create table if not exists public.team_invites (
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
    execute format('create table if not exists public.%I (
       id uuid primary key default gen_random_uuid(),
       team_id uuid not null references public.teams on delete cascade,
       name varchar(100) not null,
       data json not null
    )', relation);
  end loop;
end $$;

