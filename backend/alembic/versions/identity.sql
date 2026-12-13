create table if not exists public.users (
  id uuid primary key default gen_random_uuid(),
  email varchar(254) unique check (email is null or email = lower(email)),
  password_hash text,
  email_verified_at timestamptz,
  github_id varchar(40) unique
);
create table if not exists public.auth_sessions (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.users on delete cascade,
  expires_at timestamptz not null,
  revoked_at timestamptz
);
create index if not exists auth_sessions_user_idx on public.auth_sessions(user_id);
create index if not exists auth_sessions_expiry_idx on public.auth_sessions(expires_at);
create table if not exists public.refresh_tokens (
  id uuid primary key default gen_random_uuid(),
  session_id uuid not null references public.auth_sessions on delete cascade,
  token_hash varchar(64) not null unique,
  expires_at timestamptz not null,
  used_at timestamptz
);
create index if not exists refresh_tokens_session_idx on public.refresh_tokens(session_id);
do $$
declare relation text;
begin
  foreach relation in array array['password_reset_tokens','email_verification_tokens'] loop
    execute format('create table if not exists public.%I (
      id uuid primary key default gen_random_uuid(),
      user_id uuid not null references public.users on delete cascade,
      token_hash varchar(64) not null unique,
      expires_at timestamptz not null,
      used_at timestamptz
    )', relation);
    execute format('create index if not exists %I on public.%I (user_id)', relation || '_user_idx', relation);
    execute format('create index if not exists %I on public.%I (expires_at)', relation || '_expiry_idx', relation);
  end loop;
end $$;

-- Adopt existing local profile IDs before repointing the legacy identity foreign key.
insert into public.users(id) select id from public.profiles on conflict (id) do nothing;
do $$
declare constraint_name text;
begin
  for constraint_name in
    select c.conname
    from pg_constraint c
    join pg_class referenced on referenced.oid = c.confrelid
    join pg_namespace n on n.oid = referenced.relnamespace
    where c.conrelid = 'public.profiles'::regclass
      and c.contype = 'f' and n.nspname = 'auth' and referenced.relname = 'users'
  loop
    execute format('alter table public.profiles drop constraint %I', constraint_name);
  end loop;
  if not exists (
    select 1 from pg_constraint
    where conrelid = 'public.profiles'::regclass and confrelid = 'public.users'::regclass and contype = 'f'
  ) then
    alter table public.profiles add constraint profiles_account_fk
      foreign key (id) references public.users on delete cascade;
  end if;
end $$;
