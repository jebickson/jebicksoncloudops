# Move existing data to Neon

The application uses standard PostgreSQL. A new Neon installation only needs the setup in [README.md](../README.md). Existing installations can transfer their workspace data, or run the baseline in place on a restored PostgreSQL database. The Alembic baseline preserves profile IDs and replaces the previous profile identity foreign key. The old password hashes and sessions are excluded from the transfer.

## Export existing data

1. Put the old installation into a maintenance window, and take a backup before exporting. Keep the dump and CSV in a protected directory outside the repository or under the ignored `backups/` directory. Use direct connections for `pg_dump` and `pg_restore`.
2. Using `psql` against the legacy database, export the verified email identities required by the new login system:

   ```sql
   \copy (SELECT id, CASE WHEN email_confirmed_at IS NOT NULL THEN lower(email) END AS email, email_confirmed_at AS email_verified_at FROM auth.users) TO 'legacy-users.csv' WITH (FORMAT csv, HEADER true)
   ```

3. Export the application tables. This PowerShell example uses a PostgreSQL connection service named `legacy`. Store its connection configuration outside the repository.

   ```powershell
   $workspaceTables = @(
     'profiles','teams','team_members','projects','repositories','deployments',
     'deployment_logs','containers','clusters','pipelines','pipeline_runs','metrics',
     'environment_variables','database_connections','notifications','audit_logs',
     'integrations','cost_records','security_reports','team_invites'
   )
   $workspaceDumpOptions = $workspaceTables | ForEach-Object { "--table=public.$_" }
   pg_dump --dbname=service=legacy --format=custom --data-only --file=workspace.pgdump @workspaceDumpOptions
   ```

## Import and validate

1. Use an empty Neon database and run `uv run alembic upgrade head` with its direct owner connection after creating the runtime role. If importing into a candidate branch, run it against that branch’s direct URL.
2. Start `psql` in the protected export directory using the Neon owner connection. Run [import-identities.sql](../backend/alembic/import-identities.sql) with the absolute path to the script. For legacy profiles without a verified email export, add a row containing only the matching profile ID to `public.users` before restoring the profile data. Those placeholders cannot sign in. Associate them with verified email addresses through a trusted administrative recovery process.
3. Restore application data using the direct owner connection. The example uses a connection service named `neon_direct`. Conflicts abort the transaction and leave the existing target data in place.

   ```sh
   pg_restore --dbname=service=neon_direct --data-only --single-transaction --exit-on-error --no-owner --no-privileges workspace.pgdump
   ```

4. Compare source and target counts for profiles, teams, projects, deployments, and any business-critical table. Keep the original `SECRET_ENCRYPTION_KEY` to open existing encrypted environment values and integration credentials.
5. Enable account email and ask imported users to use **Forgot password**. Test two accounts with different project memberships before switching the production connection. Keep the source backup and previous installation available until validation is complete.

The application never reads from the legacy identity provider. Use the export steps only to transfer an existing installation. Optional GitHub sign-in can be linked after a user regains access to their account.
