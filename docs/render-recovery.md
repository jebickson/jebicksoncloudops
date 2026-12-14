# Render deployment recovery

## Migrate and verify the Neon target

In the Neon Console, open **Connect** for the branch and database used by Render. Copy the **direct** endpoint with the owner role. Enter the URL at the PowerShell prompt so it stays out of command history and console output.

```powershell
cd backend
uv sync --locked
$jebiDirect = Read-Host 'Neon direct owner URL' -AsSecureString
$env:DIRECT_DATABASE_URL = [System.Net.NetworkCredential]::new('', $jebiDirect).Password
uv run alembic upgrade head
uv run alembic current
Remove-Item Env:DIRECT_DATABASE_URL
Remove-Variable jebiDirect
```

The current revision is `20261213_01`. If the API role was created after the first migration, run [runtime.sql](../backend/alembic/versions/runtime.sql) in Neon’s SQL Editor as the owner. Use a pooled URL for `jebicloudops_runtime` in Render. Confirm the branch and database match the migration target and keep the TLS options copied from Neon. The database owner bypasses row-level security, so the API rejects owner connections.

## Redeploy

1. Push the fix to the branch connected to Render. In the existing Render service, confirm **Settings → Health Checks → Health Check Path** is `/readyz`. For a Blueprint-managed service, verify the synced Blueprint set this value.
2. In **Environment**, confirm `APP_MODE=production`, the pooled `DATABASE_URL`, the existing `JWT_SECRET_KEY` and `SECRET_ENCRYPTION_KEY`, and `APP_URL` and `CORS_ORIGINS` both equal `https://jebicksoncloudops.vercel.app`. Keep the direct owner URL in the migration environment.
3. In Render, use **Manual Deploy → Deploy latest commit** if the CI-gated deployment did not already start. Keep the Docker command and Render-provided `PORT` at their defaults. Review the first `Database readiness failed (...)` message if the service does not become ready. It distinguishes a missing migration or grant from a rejected runtime role or database connection.
4. In the existing Vercel project, set server-side `API_URL=https://jebicloudops-api.onrender.com` and `NEXT_PUBLIC_APP_URL=https://jebicksoncloudops.vercel.app`. Redeploy the frontend from the same commit.

```powershell
curl.exe --fail --max-time 15 https://jebicloudops-api.onrender.com/health
curl.exe --fail --max-time 15 https://jebicloudops-api.onrender.com/readyz
curl.exe --fail --max-time 20 https://jebicksoncloudops.vercel.app/api/auth/config
```

`/health` confirms the process responds. `/readyz` confirms the runtime role can reach the database and core tables. `/api/auth/config` confirms the Next.js proxy can reach FastAPI and should report `"demo":false`. Test registration and sign-in in the browser after all three checks pass.

See [Render health checks](https://render.com/docs/health-checks) and [Neon connection pooling](https://neon.com/docs/connect/connection-pooling).
