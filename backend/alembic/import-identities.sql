-- Run with psql from the protected directory containing legacy-users.csv.
-- Columns: id, email, email_verified_at. Export only verified legacy emails.
\set ON_ERROR_STOP on
begin;
create temporary table legacy_identities (
  id uuid primary key,
  email varchar(254) unique,
  email_verified_at timestamptz
) on commit drop;
\copy legacy_identities (id, email, email_verified_at) from 'legacy-users.csv' with (format csv, header true)

-- Populate missing identities without changing any existing email or password.
insert into public.users (id, email, email_verified_at)
select id, lower(email), email_verified_at from legacy_identities
on conflict (id) do update set email = excluded.email, email_verified_at = excluded.email_verified_at
where public.users.email is null;
commit;
