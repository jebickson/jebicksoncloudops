# JebiCloudOps

JebiCloudOps is an internal developer platform built by Jebickson. It brings project configuration, deployments, logs, telemetry, and team access into a single workspace. The default demo runs locally with SQLite and includes seeded, explicitly labeled simulations. A configured installation uses Supabase Auth and PostgreSQL.

## Features

- Responsive landing page and workspace, light and dark themes, global search, and a Ctrl/Cmd+K command palette.
- Project CRUD with team isolation, deployment history, staging and production simulations, redeploy, rollback, filtered logs, and persistent settings.
- Supabase registration, email confirmation, password recovery, password changes, and GitHub sign-in. GitHub repository access uses a separate, scoped credential.
- Team workspaces, role-based access, single-use invitations, audit events, and per-user notifications.
- Encrypted environment values, cloud cost estimates and budgets, a database health check, and local troubleshooting. Optional OpenAI receives only a fixed troubleshooting topic and prompt.
- Optional Render deployment operations, GitHub workflow dispatch, in-cluster read-only Kubernetes inventory, a loopback Docker agent, and Prometheus monitoring.

## Architecture

```mermaid
flowchart LR
    Browser["Browser / Next.js App Router"] -->|"Email and GitHub OAuth"| Auth["Supabase Auth"]
    Browser -->|"REST with bearer token"| API["FastAPI"]
    API -->|"Verify access token"| Auth
    API -->|"SQLAlchemy + workspace authorization"| DB["Supabase PostgreSQL"]
    API -->|"Local demo mode"| SQLite["SQLite"]
    API -->|"Server-side, when configured"| Providers["GitHub / Render / Kubernetes / Docker agent"]
    Prom["Prometheus"] -->|"Scrape"| API
    Grafana["Grafana"] -->|"Query"| Prom
```

Next.js, TypeScript, Tailwind CSS, shadcn/ui components, Lucide, Recharts, and Framer Motion power the web app. FastAPI, Pydantic, SQLAlchemy, psycopg, and Fernet power the API. Docker, Kubernetes, Terraform, GitHub Actions, Prometheus, and Grafana support delivery and operations.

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

The demo identity is browser-specific. SQLite stores projects and settings on disk, or in the Compose `demo-data` volume. A separate browser profile starts a separate seeded workspace. Demo actions can create records, exercise roles and invitations, test the local database connection, and simulate container or deployment state changes.

## Environment variables

See [the environment template](.env.example). No provider key is required for the local demo. Next.js reads frontend settings from `frontend/.env.local` or the frontend host’s build environment.

| Scope | Variables |
| --- | --- |
| Frontend production | `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`, `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_APP_URL` |
| Backend production | `APP_MODE=production`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `DATABASE_URL`, `CORS_ORIGINS`, `SECRET_ENCRYPTION_KEY` |
| Optional backend | `GITHUB_WEBHOOK_SECRET`, `GITHUB_WORKFLOW`, `RENDER_API_KEY`, `RENDER_SERVICES`, `OPENAI_API_KEY`, `OPENAI_MODEL`, `REDIS_URL`, `METRICS_TOKEN`, `PROMETHEUS_URL`, `PROMETHEUS_TEAM_IDS`, `CONTAINER_AGENT_URL`, `CONTAINER_AGENT_TOKEN`, `CONTAINER_AGENT_TEAM_ID`, `KUBERNETES_TEAM_ID`, `KUBERNETES_NAMESPACE` |

Keep service-role keys, the database connection string, and encryption keys on the backend. Generate the Fernet key once and retain it in the secret store across releases:

```sh
cd backend
uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

## Supabase setup

1. Create a Supabase project. Run [the workspace migration](supabase/migrations/202612130001_workspace.sql) once in the SQL Editor. For subsequent migrations, use a versioned process such as the Supabase CLI.
2. In **Authentication → Sign In / Providers**, enable Email and require email confirmation. Configure SMTP and review email rate limits before a public rollout.
3. In **Authentication → URL Configuration**, set **Site URL** to the final Vercel origin. Add the exact callback URLs `https://YOUR-APP.vercel.app/auth/callback?next=overview` and `https://YOUR-APP.vercel.app/auth/callback?next=reset`. For local development add the corresponding `http://localhost:3000/auth/callback?next=overview` and `?next=reset` URLs. Default PKCE links depend on the browser where the flow started. For cross-device email verification, configure a token-hash email template that goes directly to the app callback with `token_hash={{ .TokenHash }}&type=email`. For password recovery, use `type=recovery&next=reset`.
4. For GitHub sign-in, create a GitHub OAuth app and set its **Authorization callback URL** to `https://YOUR-PROJECT.supabase.co/auth/v1/callback`. Enter the GitHub client ID and secret under the Supabase GitHub provider. The API does not use these OAuth application secrets.
5. Use **Connect → Session pooler** for the backend connection string, with `sslmode=require`. Percent-encode reserved characters in the password. For an installation-specific role, create a LOGIN role named `jebicloudops_backend` without admin privileges, then apply [backend-role.sql](supabase/backend-role.sql). The pooler username for a custom role includes the project reference as described in Supabase’s connection dialog.
6. Use the publishable key and project URL on Vercel. Set the service-role key and connection string on Render. Sign in with two separate users and confirm that writes and data remain scoped to their workspaces.

References for [the Supabase connection dialog](https://supabase.com/docs/guides/database/connecting-to-postgres), [redirect URLs](https://supabase.com/docs/guides/auth/redirect-urls), and [GitHub sign-in](https://supabase.com/docs/guides/auth/social-sign-in/auth-github).

## Publish the repository

Create an empty GitHub repository named `jebicksoncloudops` in your account. From this workspace, replace `YOUR_GITHUB_USERNAME` before running:

```sh
git status --short
git add .
git diff --cached --stat
git commit -m "Build JebiCloudOps developer platform"
git branch -M main
git remote add origin https://github.com/YOUR_GITHUB_USERNAME/jebicksoncloudops.git
git push -u origin main
```

If `origin` already exists, inspect it with `git remote -v` and use `git remote set-url origin https://github.com/YOUR_GITHUB_USERNAME/jebicksoncloudops.git` if it points to a different repository.

## Deploy the API to Render

1. Complete Supabase setup and choose the frontend origin you plan to use. You can add or correct that origin after creating the Vercel project.
2. In Render, select **New → Blueprint**, connect GitHub, and choose the `jebicksoncloudops` repository and `main` branch. Render reads the root [render.yaml](render.yaml).
3. Enter `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `DATABASE_URL`, `SECRET_ENCRYPTION_KEY`, and the exact HTTPS frontend origin in `CORS_ORIGINS`. Select the intended plan before applying. The example requests the Free plan.
4. Apply the Blueprint and wait for the service to become healthy. Open `https://YOUR-SERVICE.onrender.com/health`. The expected mode is `production`. Copy the service’s HTTPS URL for Vercel.
5. Add any optional integrations in the service’s **Environment** panel. Keep GitHub CI checks enabled if you use the Blueprint’s automatic deployment after checks pass.

The Docker image runs `uvicorn app.main:app --host 0.0.0.0 --port "$PORT"` and exposes `/health` for database readiness. See [the Render Blueprint reference](https://render.com/docs/blueprint-spec).

## Deploy the frontend to Vercel

1. Select **Add New → Project** in Vercel, import `jebicksoncloudops`, and choose **Next.js**.
2. Set **Root Directory** to `frontend`, **Production Branch** to `main`, and use Node.js 22 or a supported newer LTS release.
3. In **Environment Variables**, set `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`, `NEXT_PUBLIC_API_URL` (the Render origin), and `NEXT_PUBLIC_APP_URL` (the final Vercel origin). Apply the variables to the intended environments. Use separate backend and auth projects when you want isolated previews.
4. Select **Deploy**. If Vercel assigns a different domain, update `NEXT_PUBLIC_APP_URL` and redeploy, then update Render’s `CORS_ORIGINS` and Supabase’s allowed URLs.
5. Verify registration, login, CRUD, and persistence from the final URL.

See [Vercel’s monorepo setup](https://vercel.com/docs/monorepos) and [build settings](https://vercel.com/docs/builds/configure-a-build).

## Optional integrations

- **GitHub**: In **Settings**, connect a fine-grained token scoped to the repositories you need. Use read access for metadata and contents. Add Actions read access to inspect runs and Actions write access only where workflow dispatch is required. Set `GITHUB_WORKFLOW` to the approved workflow filename on the API host. It must declare `workflow_dispatch`. GitHub’s webhook can target `/api/webhooks/github` with a matching `GITHUB_WEBHOOK_SECRET`. The endpoint verifies delivery signatures. Repository and workflow history is fetched on demand through the repository connection.
- **Render**: Set `RENDER_API_KEY` and `RENDER_SERVICES` to a JSON map of JebiCloudOps project UUIDs to Render service IDs. A binding enables **Render (production)** for authorized administrators of that project. Render uses the service’s provider-side build settings and branch. **Refresh** queries the provider for status and URL. Live provider build output remains in Render. Render rollback availability depends on eligible prior deploys. [Trigger deploy](https://api-docs.render.com/reference/create-deploy) · [Roll back deploy](https://api-docs.render.com/reference/rollback-deploy)
- **Prometheus and Grafana**: For the demo, set a local `GRAFANA_ADMIN_PASSWORD` and run `docker compose --profile monitoring up --build --wait`. Prometheus is at port 9090 and Grafana at port 3001. In production, give Prometheus the `METRICS_TOKEN` as a bearer credential. Set the trusted internal `PROMETHEUS_URL` and `PROMETHEUS_TEAM_IDS` JSON array on the API host to authorize platform telemetry for selected workspaces.
- **Redis**: Set `REDIS_URL` to a trusted instance for a shared rate limiter. The optional local Compose service is available through `docker compose --profile redis up` with `REDIS_URL=redis://redis:6379/0`. The application falls back to a bounded in-memory limiter.
- **Kubernetes**: Change the images in [kubernetes/](kubernetes/) to immutable registry references and create the `jebicloudops-api-env` Secret in that namespace. Build the frontend with the public TLS API and application origins. Run `kubectl kustomize kubernetes` to review, then apply with `kubectl apply -k kubernetes`. Configure TLS routes to both ClusterIP services. For read-only inventory, set `KUBERNETES_TEAM_ID` and `KUBERNETES_NAMESPACE=jebicloudops`, apply [inventory-rbac.yaml](kubernetes/optional/inventory-rbac.yaml), and apply the [service-account patch](kubernetes/optional/inventory-patch.yaml) with `kubectl -n jebicloudops patch deployment jebicloudops-api --patch-file kubernetes/optional/inventory-patch.yaml`. The service account may only list pods, services, and deployments within the configured namespace.
- **Docker agent**: Run [container_agent.py](scripts/container_agent.py) on the same trusted host and network namespace as the API. Set `CONTAINER_AGENT_ALLOWLIST` to explicit container names, set the shared token on both processes, and set `CONTAINER_AGENT_URL=http://127.0.0.1:8787` and `CONTAINER_AGENT_TEAM_ID` on the API. The agent requires local Docker CLI access and binds only to loopback.
- **OpenAI**: Configure `OPENAI_API_KEY` and optionally `OPENAI_MODEL`. The browser can opt in to sending a fixed topic prompt. Freeform messages and logs stay on the platform and are handled by local rules.
- **AWS**: The [Terraform example](terraform/) defines an opt-in ECR repository with image scanning and lifecycle rules. Use `terraform -chdir=terraform fmt -check`, `terraform -chdir=terraform init`, and `terraform -chdir=terraform validate` for local review. `create_registry` defaults to false.

## API and tests

Use `/docs` or `/openapi.json` for the REST contract. Applications send a bearer token to the API. Team endpoints are rooted at `/api/teams/{team_id}`. The UI polls logs and deployment state within the selected workspace.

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

## Security and operational boundaries

The backend validates identity with Supabase, scopes data access to team membership, and enforces write roles for protected actions. PostgreSQL RLS limits direct Supabase reads and blocks anonymous client access to workspace tables. The backend database role is trusted with workspace data and enforces API authorization. SQLAlchemy binds user input. Provider requests use fixed endpoints or explicitly configured infrastructure targets. Repository URLs accept canonical HTTPS GitHub paths. The app stores commands as project metadata. External build systems run builds using their configured isolation and permissions.

Workspace variables and GitHub tokens are encrypted on the backend. Log redaction matches common secret formats and removes known workspace variable values from agent logs. Limit what your applications write to logs because arbitrary secrets may lack recognizable formats. In production, use trusted TLS endpoints, a secret store, monitored external integrations, and scoped provider credentials.

## Limitations and future improvements

Hosted services and third-party flows require external accounts, credentials, and end-to-end acceptance testing. Demo data includes simulated metrics, deployments, containers, cluster workloads, pipeline runs, and security reports. Live capabilities vary by integration.

Actual cloud billing ingestion, external database registration, provider-side secret synchronization, provider build-log ingestion, automatic GitHub webhook reconciliation, event streaming, and email notifications are future extensions. Team roles govern shared project access. Service account inventory is namespace-scoped and omits live cluster utilization. For a customer rollout, add durable background job reconciliation for provider requests, integration-specific quotas, disaster recovery tests, and production telemetry alert delivery.

**Developer** · Jebickson  
**Repository** · `jebicksoncloudops`  
**License** · [MIT](LICENSE)
