# JebiCloudOps

JebiCloudOps is an internal developer platform built by Jebickson. It brings project configuration, deployments, logs, telemetry, and team access into a single workspace. The demo uses local SQLite and seeded, labeled simulations. A production installation uses Neon PostgreSQL, Alembic, and FastAPI authentication.

## Features

- Responsive landing page and workspace, light and dark themes, global search, and a Ctrl/Cmd+K command palette.
- Project CRUD with team isolation, deployment history, staging and production simulations, redeploy, rollback, filtered logs, and persistent settings.
- Account registration, sign-in, sign-out, and password changes. Optional email verification, password recovery, and GitHub sign-in. GitHub repository access uses a separate, scoped credential.
- Team workspaces, role-based access, single-use invitations, audit events, and per-user notifications.
- Encrypted environment values, cloud cost estimates and budgets, a database health check, and local troubleshooting. Optional OpenAI receives only a fixed troubleshooting topic and prompt.
- Optional Render deployment operations, GitHub workflow dispatch, in-cluster read-only Kubernetes inventory, a loopback Docker agent, and Prometheus monitoring.

## Architecture

```mermaid
flowchart LR
    Browser["Browser"] -->|"Same-origin HTTP-only cookies"| Web["Next.js / Vercel"]
    Web -->|"Server-side API proxy"| API["FastAPI / Render"]
    API -->|"SQLAlchemy, sessions and workspace authorization"| DB["Neon PostgreSQL"]
    API -->|"Optional identity and email flows"| Identity["GitHub / Email provider"]
    API -->|"Local demo mode"| SQLite["SQLite"]
    API -->|"Server-side, when configured"| Providers["GitHub / Render / Kubernetes / Docker agent"]
    Prom["Prometheus"] -->|"Scrape"| API
    Grafana["Grafana"] -->|"Query"| Prom
```

Next.js, TypeScript, Tailwind CSS, shadcn/ui components, Lucide, Recharts, and Framer Motion power the web app. FastAPI, Pydantic, SQLAlchemy, psycopg, Alembic, Argon2id, and Fernet power the API. Docker, Kubernetes, Terraform, GitHub Actions, Prometheus, and Grafana support delivery and operations.

## Run locally

With Docker Desktop or Docker Engine running:

```sh
docker compose up --build --wait
```

Open [the application](http://localhost:3000), select **Launch demo**, or open [the workspace directly](http://localhost:3000/workspace/overview). The API exposes [OpenAPI documentation](http://localhost:8000/docs) and a [health endpoint](http://localhost:8000/health).

For native development, install Node.js 22+ and uv. Run in two terminals:

```sh
cd backend
uv sync --locked
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

```sh
cd frontend
npm ci
npm run dev
```

The demo identity is browser-specific and stored in an HTTP-only cookie. SQLite stores projects and settings on disk, or in the Compose `demo-data` volume. Existing demo browsers adopt their previous workspace when first opened after the upgrade. A separate browser profile starts a separate seeded workspace. Demo actions can create records, exercise roles and invitations, test the local database connection, and simulate container or deployment state changes.

## Environment variables

See [the environment template](.env.example). No provider key is required for the local demo. Next.js reads frontend settings from `frontend/.env.local` or the frontend host’s build environment.

| Scope | Variables |
| --- | --- |
| Frontend production | `API_URL` (server-side Render origin), `NEXT_PUBLIC_APP_URL` (Vercel origin) |
| Backend production | `APP_MODE=production`, `DATABASE_URL` (pooled runtime role), `JWT_SECRET_KEY`, `SECRET_ENCRYPTION_KEY`, `CORS_ORIGINS`, `APP_URL` |
| Migration runner | `DIRECT_DATABASE_URL` (direct owner connection) |
| Optional authentication | `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`, `RESEND_API_KEY`, `EMAIL_FROM` |
| Other optional backend | `GITHUB_WEBHOOK_SECRET`, `GITHUB_WORKFLOW`, `RENDER_API_KEY`, `RENDER_SERVICES`, `OPENAI_API_KEY`, `OPENAI_MODEL`, `REDIS_URL`, `METRICS_TOKEN`, `PROMETHEUS_URL`, `PROMETHEUS_TEAM_IDS`, `CONTAINER_AGENT_URL`, `CONTAINER_AGENT_TOKEN`, `CONTAINER_AGENT_TEAM_ID`, `KUBERNETES_TEAM_ID`, `KUBERNETES_NAMESPACE` |

Keep database credentials and both secret keys on the backend. Generate the values separately and retain them across releases. Existing encrypted workspace data requires its original Fernet key.

```sh
cd backend
uv run python -c "import secrets; print(secrets.token_urlsafe(48))"
uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

## Neon setup and migrations

1. Create a Neon project and database. In the Neon Console, select **Connect**, choose the branch, database, and owner role, turn **Connection pooling** off, and save the direct connection string as `DIRECT_DATABASE_URL` for the migration runner only.
2. Connect with the owner URL using `psql` and create the runtime role. Use `\password` to set its password without putting it in SQL history.

   ```sql
   CREATE ROLE jebicloudops_runtime LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS;
   \password jebicloudops_runtime
   ```

3. Run migrations using the direct owner string. The initial migration grants permissions to the runtime role created in step 2. Repeating an upgrade to the same revision is safe. If you create the role after the first migration, run [runtime.sql](backend/alembic/versions/runtime.sql) as the database owner.

   ```sh
   cd backend
   uv sync --locked
   uv run alembic upgrade head
   uv run alembic current
   ```

4. In **Connect**, select `jebicloudops_runtime`, enable **Connection pooling**, and use its pooled URL as `DATABASE_URL` on the API host. Keep `sslmode=require` or stronger and retain Neon’s `channel_binding=require` when present. The API verifies PostgreSQL row security is active for its role. SQLAlchemy uses a bounded pool and reconnects stale connections.
5. For an existing installation, follow the [data-preserving transfer guide](docs/database-migration.md) before pointing Render at the new database. It preserves application IDs and encrypted values. Users with imported identities establish passwords through the email recovery flow.

See [Neon connection setup](https://neon.com/docs/connect/connect-from-any-app) and [connection pooling](https://neon.com/docs/connect/connection-pooling).

## Publish the repository

From this workspace, review and commit the migration:

```sh
git status --short
git add .
git diff --cached --stat
git commit -m "Migrate JebiCloudOps to Neon and FastAPI authentication"
git push -u origin HEAD
```

This workspace already has `origin` configured for `jebickson/jebicksoncloudops`. Inspect it with `git remote -v` before pushing.

## Deploy the API to Render

1. Complete Neon setup and run Alembic locally or in a protected migration job before deploying the free Render service. Keep the direct owner credential out of Render’s runtime environment.
2. In Render, select **New → Blueprint**, connect GitHub, and choose the `jebicksoncloudops` repository and `main` branch. Render reads the root [render.yaml](render.yaml).
3. Enter `DATABASE_URL`, `JWT_SECRET_KEY`, `SECRET_ENCRYPTION_KEY`, and the exact HTTPS Vercel origin for both `APP_URL` and `CORS_ORIGINS`. The Blueprint sets `APP_MODE=production` and requests the Free plan.
4. Apply the Blueprint and wait for the service to become healthy. Verify that `https://YOUR-SERVICE.onrender.com/readyz` returns HTTP 200 with `"status":"ready"` and `"mode":"production"`. Copy the service’s HTTPS URL for Vercel.
5. Add any optional integrations in the service’s **Environment** panel. Keep GitHub CI checks enabled if you use the Blueprint’s automatic deployment after checks pass.

The Docker image binds Uvicorn to `0.0.0.0` and Render’s `PORT`. `/health` checks process liveness. Render checks `/readyz`, which reports the latest PostgreSQL probe and returns 503 when the check fails, is still running at startup, or is stale. Run the migration before any deployment that changes the schema. Free services lack Render’s pre-deploy command. See [the recovery runbook](docs/render-recovery.md), [Render health checks](https://render.com/docs/health-checks), and [Render deployments](https://render.com/docs/deploys).

## Deploy the frontend to Vercel

1. Select **Add New → Project** in Vercel, import `jebicksoncloudops`, and choose **Next.js**.
2. Set **Root Directory** to `frontend`, **Production Branch** to `main`, and use Node.js 22 or a supported newer LTS release.
3. Set `API_URL` to the Render HTTPS origin and `NEXT_PUBLIC_APP_URL` to the frontend HTTPS origin. The Next.js API route reads `API_URL` on the server. The browser uses `/api` on the Vercel origin.
4. Select **Deploy**. If the assigned domain differs, update `NEXT_PUBLIC_APP_URL` and redeploy, then update Render’s `APP_URL` and `CORS_ORIGINS`. Use a separately configured API and database branch for isolated previews.
5. Verify registration, login, CRUD, and persistence from the final URL.

See [Vercel’s monorepo setup](https://vercel.com/docs/monorepos) and [build settings](https://vercel.com/docs/builds/configure-a-build).

## Optional integrations

- **Account email**: For SMTP, set `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM_EMAIL`, and provider credentials when required. The API uses TLS on port 465 and STARTTLS on other ports. Render Free blocks ports 25, 465, and 587. For a free Render deployment, you can use the HTTPS email adapter by setting `RESEND_API_KEY` and a verified sender in `EMAIL_FROM`. With email enabled, a signup link asks the recipient to choose their password and verify the address. Password recovery sends a single-use link. [Render SMTP restrictions](https://render.com/articles/can-i-send-email-over-smtp-from-render) · [Resend email API](https://resend.com/features/email-api)
- **GitHub sign-in**: Create a GitHub OAuth App with callback `https://YOUR-APP.vercel.app/api/auth/github/callback`. Enter `GITHUB_CLIENT_ID` and `GITHUB_CLIENT_SECRET` on Render. OAuth accounts use the verified primary GitHub address. To link a GitHub identity to an existing password account, sign in first and open `/api/auth/github`. [GitHub OAuth PKCE](https://blog.github.com/changelog/2025-07-14-pkce-support-for-oauth-and-github-app-authentication/)

- **GitHub**: In **Settings**, connect a fine-grained token scoped to the repositories you need. Use read access for metadata and contents. Add Actions read access to inspect runs and Actions write access only where workflow dispatch is required. Set `GITHUB_WORKFLOW` to the approved workflow filename on the API host. It must declare `workflow_dispatch`. GitHub’s webhook can target `/api/webhooks/github` with a matching `GITHUB_WEBHOOK_SECRET`. The endpoint verifies delivery signatures. Repository and workflow history is fetched on demand through the repository connection.
- **Render**: Set `RENDER_API_KEY` and `RENDER_SERVICES` to a JSON map of JebiCloudOps project UUIDs to Render service IDs. A binding enables **Render (production)** for authorized administrators of that project. Render uses the service’s provider-side build settings and branch. **Refresh** queries the provider for status and URL. Live provider build output remains in Render. Render rollback availability depends on eligible prior deploys. [Trigger deploy](https://api-docs.render.com/reference/create-deploy) · [Roll back deploy](https://api-docs.render.com/reference/rollback-deploy)
- **Prometheus and Grafana**: For the demo, set a local `GRAFANA_ADMIN_PASSWORD` and run `docker compose --profile monitoring up --build --wait`. Prometheus is at port 9090 and Grafana at port 3001. In production, give Prometheus the `METRICS_TOKEN` as a bearer credential. Set the trusted internal `PROMETHEUS_URL` and `PROMETHEUS_TEAM_IDS` JSON array on the API host to authorize platform telemetry for selected workspaces.
- **Redis**: Set `REDIS_URL` to a trusted instance for a shared rate limiter. The optional local Compose service is available through `docker compose --profile redis up` with `REDIS_URL=redis://redis:6379/0`. The application falls back to a bounded in-memory limiter.
- **Kubernetes**: Change the images in [kubernetes/](kubernetes/) to immutable registry references and create the `jebicloudops-api-env` Secret in that namespace. Build the frontend with the public TLS API and application origins. Run `kubectl kustomize kubernetes` to review, then apply with `kubectl apply -k kubernetes`. Configure TLS routes to both ClusterIP services. For read-only inventory, set `KUBERNETES_TEAM_ID` and `KUBERNETES_NAMESPACE=jebicloudops`, apply [inventory-rbac.yaml](kubernetes/optional/inventory-rbac.yaml), and apply the [service-account patch](kubernetes/optional/inventory-patch.yaml) with `kubectl -n jebicloudops patch deployment jebicloudops-api --patch-file kubernetes/optional/inventory-patch.yaml`. The service account may only list pods, services, and deployments within the configured namespace.
- **Docker agent**: Run [container_agent.py](scripts/container_agent.py) on the same trusted host and network namespace as the API. Set `CONTAINER_AGENT_ALLOWLIST` to explicit container names, set the shared token on both processes, and set `CONTAINER_AGENT_URL=http://127.0.0.1:8787` and `CONTAINER_AGENT_TEAM_ID` on the API. The agent requires local Docker CLI access and binds only to loopback.
- **OpenAI**: Configure `OPENAI_API_KEY` and optionally `OPENAI_MODEL`. The browser can opt in to sending a fixed topic prompt. Freeform messages and logs stay on the platform and are handled by local rules.
- **AWS**: The [Terraform example](terraform/) defines an opt-in ECR repository with image scanning and lifecycle rules. Use `terraform -chdir=terraform fmt -check`, `terraform -chdir=terraform init`, and `terraform -chdir=terraform validate` for local review. `create_registry` defaults to false.

## API and tests

Use the API’s `/docs` or `/openapi.json` for the REST contract. The browser uses the same-origin proxy with HTTP-only session cookies. Team endpoints are rooted at `/api/teams/{team_id}`. The UI polls logs and deployment state within the selected workspace.

The [developer operations guide](docs/operations.md) covers access roles, deployment workflows, API routes, Docker, Kubernetes, and troubleshooting.

```sh
cd backend
uv run ruff check app tests
uv run pytest -q
cd ../frontend
npm run lint -- --max-warnings 0
npm run build
npm run typecheck
npx playwright install chromium
npm run test:e2e
```

Start the demo API and web app before the browser tests. The browser suite covers navigation, desktop and mobile layouts, project persistence and edit/delete, deployment simulation, secret masking, search, and the Kubernetes viewer. The backend suite exercises authentication, authorization, tenancy, CRUD, deployment workflows, redaction, webhook signatures, and rate limiting.

Set `POSTGRES_TEST_ADMIN_URL` to a disposable TLS-enabled PostgreSQL test server to run the Alembic and RLS integration test. It creates and removes its own test database. To check the production-mode browser flow, run `npm run test:e2e -- tests/auth.spec.ts` with `E2E_AUTH_MODE=production` and `E2E_BASE_URL` set to a test frontend connected to a production-mode API. This test expects email delivery to be disabled in the test installation so registration can establish a session immediately.

## Security and operational boundaries

FastAPI hashes passwords with Argon2id, issues 10-minute JWT access cookies, and verifies their server-side session on each protected request. Refresh tokens rotate and expire after a 30-day absolute session lifetime. Refresh and recovery tokens are stored as hashes. Replay revokes the session. HTTPS deployments use host-only, HTTP-only, Secure cookies. State-changing requests require an exact approved Origin. Team membership and write roles are checked before setting the transaction-scoped PostgreSQL RLS context. SQLAlchemy binds user input and provider calls use configured endpoints.

Workspace variables and GitHub tokens are encrypted on the backend. Log redaction matches common secret formats and removes known workspace variable values from agent logs. Limit what your applications write to logs because arbitrary secrets may lack recognizable formats. In production, use trusted TLS endpoints, a secret store, monitored external integrations, and scoped provider credentials.

## Limitations and future improvements

Hosted services and third-party flows require external accounts, credentials, and end-to-end acceptance testing. Password recovery and email verification require SMTP or Resend. Existing password hashes are not copied from the legacy identity provider. Render Free may have a cold start. Demo data includes simulated metrics, deployments, containers, cluster workloads, pipeline runs, and security reports. Live capabilities vary by integration.

Actual cloud billing ingestion, external database registration, provider-side secret synchronization, provider build-log ingestion, automatic GitHub webhook reconciliation, event streaming, and email notifications are future extensions. Team roles govern shared project access. Service account inventory is namespace-scoped and omits live cluster utilization. For a customer rollout, add durable background job reconciliation for provider requests, integration-specific quotas, disaster recovery tests, and production telemetry alert delivery.

**Developer** · Jebickson  
**Repository** · `jebicksoncloudops`  
**License** · [MIT](LICENSE)
