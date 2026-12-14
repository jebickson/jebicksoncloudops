# Developer operations guide

## Workspaces and access

The application creates a personal workspace on first sign-in. Use **Teams** to create a shared workspace and switch to it from the sidebar. Owners can invite administrators, developers, and viewers. Administrators can invite developers and viewers. Use **Manage access** to change or revoke membership. Team members inherit access to that team’s projects.

| Role | Default access |
| --- | --- |
| Owner | Team administration, provider controls, project deletion, project writes, and read access |
| Admin | Developer and viewer membership, provider controls, project deletion, project writes, and read access |
| Developer | Project writes, GitHub repository connection, demo deployment actions, and read access |
| Viewer | Read access to shared project and infrastructure data |

In production, share the single-use invitation code with the intended recipient. They enter it while signed in with the verified email address used for the invitation.
Recipients can verify that address through account email or GitHub sign-in.

## From repository to deployment

1. Create a project with a GitHub URL and branch, or connect GitHub in **Settings** and import an authorized repository.
2. Check the framework, branch, and environment on the project detail page. Build and start commands document the project’s runtime configuration. Set actual commands at the external provider for live builds.
3. Create a simulated deployment from the project page to exercise the workflow. For real deployments, bind the project UUID to an authorized Render service and select the live deployment source.
4. Open **Deployments** to inspect status, provider, duration, and outcome. Use **Refresh** on a Render record to fetch provider state. Open **Logs** for platform deployment events. Use the provider console to inspect its raw build output.
5. Redeploy the selected revision or roll back to a supported earlier successful deployment. Check the resulting deployment record and the service’s health.

## API sessions and routes

For the full schema and request bodies, use the API’s `/docs` and `/openapi.json`. The browser sends HTTP-only session cookies through the same-origin Next.js proxy. Write requests must include the approved frontend Origin. Resource IDs are UUIDs. Read and write operations use the selected workspace under `/api/teams/{team_id}`.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | Check process liveness |
| GET | `/readyz` | Check database readiness |
| POST | `/api/auth/register`, `/api/auth/login` | Create an account or establish a session |
| POST | `/api/auth/refresh`, `/api/auth/logout` | Rotate or end a session |
| POST | `/api/auth/forgot-password`, `/api/auth/reset-password` | Send or redeem a password recovery link |
| GET | `/api/me` | Read your platform profile |
| GET | `/api/teams` | Discover workspaces available to the current user |
| GET, POST | `/api/teams/{team_id}/projects` | List or create projects |
| GET, PUT, DELETE | `/api/teams/{team_id}/projects/{project_id}` | Read, update, or delete a project |
| POST | `/api/teams/{team_id}/projects/{project_id}/deployments` | Create a provider or simulated deployment |
| GET | `/api/teams/{team_id}/logs` | Search workspace deployment records and log entries |
| GET | `/api/teams/{team_id}/variables` | List variable metadata |

The API uses `401` for a missing or invalid identity, `404` for a resource outside the caller’s workspace, `403` when a member’s role is insufficient, and `409` when a configured action is unavailable or conflicts with existing state.

## Docker and Kubernetes

Use **Containers → Generate configuration** for a starter Dockerfile and Compose definition. Review the image, dependency lockfile, build context, exposed port, and entry point before building. The platform’s Compose setup runs the native web and API services. Use the optional loopback agent only on a trusted machine with explicitly allowed containers.

**Kubernetes** shows resource types, namespaces, replica status, and a read-only YAML view. In a configured cluster, check namespace inventory permissions and the API pod’s service account if the inventory is unavailable. The YAML view summarizes observed resources. Deployment templates for the platform live in [kubernetes/](../kubernetes/).

## Secrets and troubleshooting

- Create a variable for the intended project and environment. Enter a replacement value to rotate it. Run any required provider-side update through the provider’s secret manager.
- If auth redirects back to sign-in, verify that `API_URL` points to the intended Render service and that `APP_URL`, `CORS_ORIGINS`, and `NEXT_PUBLIC_APP_URL` agree. For GitHub sign-in, check the OAuth callback and use the same browser to complete the flow.
- If the API is unhealthy, verify that Alembic has reached head and that `DATABASE_URL` uses Neon’s pooled hostname, TLS options, and restricted runtime role. Check the separate direct URL if an Alembic migration fails.
- If project builds fail, focus on the first error. Compare the selected revision, runtime version, lockfile, and provider build settings with a previous successful run.
- If a chart is empty in production, verify the Prometheus endpoint and the designated workspace ID. The demo source is identified separately from platform telemetry.

See [README.md](../README.md) for local setup, environment variables, and provider deployment steps.
