import hashlib
import hmac
import re
from typing import Literal
from uuid import UUID

import httpx
from fastapi import HTTPException, Request
from sqlalchemy import delete, select, text, update

from . import schemas as forms
from . import store as db
from .demo import add
from .main import ADMINS, WRITERS, Context, by_team, event, owned, record, records, require
from .security import redact

GUIDANCE = {
    "deployment": "Inspect the first failing build step. Confirm the selected branch, lockfile, build command and runtime version. Re-run the previous known-good revision if the provider supports it.",
    "logs": "Start with the earliest error and correlate its timestamp across the application and deployment logs. Compare the failing request with a successful one.",
    "docker": "Use a multi-stage build, copy the lockfile before application files, use a minimal pinned runtime image and run the final image as a non-root user.",
    "pipeline": "Split build, test, security scan and deploy into separate jobs. Pass the exact build artifact to deployment and protect production with a reviewer gate.",
    "kubernetes": "Check pod conditions and namespace events, then inspect probes, resource requests and recent rollouts. Compare the desired replica count with the ready count.",
}


def outbound(method, url, headers=None, **kwargs):
    try:
        response = httpx.request(method, url, headers=headers, timeout=10, follow_redirects=False, **kwargs)
        if response.is_success:
            return response.json() if response.content else {}
    except (httpx.HTTPError, ValueError):
        pass
    raise HTTPException(502, "The configured integration did not complete the request")


def github(token, path, method="GET", **kwargs):
    return outbound(
        method,
        f"https://api.github.com{path}",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
        **kwargs,
    )


def notify_members(connection, team, message, severity):
    for member in connection.execute(
        select(db.members.c.user_id, db.profiles.c.preferences)
        .join(db.profiles, db.profiles.c.id == db.members.c.user_id)
        .where(db.members.c.team_id == team)
    ):
        if member.preferences.get("notifications", True):
            add(
                connection,
                db.notifications,
                team_id=team,
                user_id=member.user_id,
                message=message,
                severity=severity,
                read=False,
            )


def register(app, config):
    root = "/api/teams/{team_id}"

    def complete(connection, team, deployment_id, project_name, status, source):
        severity = "error" if status == "failed" else "info"
        message = redact(f"{project_name} {source} deployment {status}")
        add(
            connection,
            db.logs,
            team_id=team,
            deployment_id=deployment_id,
            severity=severity,
            source=project_name,
            message=message,
        )
        if status in {"success", "failed"}:
            notify_members(connection, team, message, severity)

    def create_run(context, project, payload, previous=None, rollback=False):
        connection, actor, team, role = context
        require(role, WRITERS)
        provider_id, url = "", ""
        if payload.use_provider:
            require(role, ADMINS)
            service = config.render_services.get(project["id"], "")
            if config.demo or not config.render_api_key or not re.fullmatch(r"srv-[a-z0-9]+", service):
                raise HTTPException(409, "Render has not been enabled for this project")
            if payload.environment != "production":
                raise HTTPException(409, "This Render binding supports production")
            headers = {"Authorization": f"Bearer {config.render_api_key}"}
            if rollback:
                target = previous["provider_id"]
                if not re.fullmatch(r"dep-[a-z0-9]+", target):
                    raise HTTPException(409, "This Render deployment cannot be used as a rollback target")
                data = outbound(
                    "POST",
                    f"https://api.render.com/v1/services/{service}/rollback",
                    headers=headers,
                    json={"deployId": target},
                )
            else:
                parameters = {"clearCache": "do_not_clear"}
                if previous and re.fullmatch(r"[a-f0-9]{40}", previous["revision"]):
                    parameters["commitId"] = previous["revision"]
                data = outbound(
                    "POST",
                    f"https://api.render.com/v1/services/{service}/deploys",
                    headers=headers,
                    json=parameters,
                )
            provider_id = data.get("id", "")
            if not re.fullmatch(r"dep-[a-z0-9]+", provider_id):
                raise HTTPException(502, "Render did not return a deployment ID")
            source, status = "render", "building"
        else:
            source, status = "demo", "success"
        identifier = add(
            connection,
            db.deployments,
            team_id=team,
            project_id=project["id"],
            name=project["name"],
            duration_seconds="" if payload.use_provider else "3",
            environment=payload.environment,
            source=source,
            status=status,
            provider_id=provider_id,
            url=url,
            revision=(data.get("commit") or {}).get("id") or "provider branch"
            if payload.use_provider
            else previous["revision"]
            if previous
            else project["branch"],
        )
        event(connection, team, actor, "deployment.created", project["id"])
        complete(connection, team, identifier, project["name"], status, source)
        return owned(connection, db.deployments, team, identifier)

    @app.get(root + "/deployments")
    def list_deployments(context: Context):
        connection, _, team, _ = context
        return records(
            connection, by_team(db.deployments, team).order_by(db.deployments.c.created_at.desc()).limit(200)
        )

    @app.post(root + "/projects/{project_id}/deployments", status_code=201)
    def deploy(project_id: UUID, payload: forms.Deployment, context: Context):
        connection, _, team, _ = context
        return create_run(context, owned(connection, db.projects, team, project_id), payload)

    @app.post(root + "/deployments/{deployment_id}/{action}", status_code=201)
    def deployment_action(
        deployment_id: UUID, action: Literal["redeploy", "rollback", "refresh"], context: Context
    ):
        connection, _, team, role = context
        previous = owned(connection, db.deployments, team, deployment_id)
        project = owned(connection, db.projects, team, previous["project_id"])
        if action == "refresh":
            require(role, ADMINS)
            service = config.render_services.get(project["id"], "")
            identifier = previous["provider_id"]
            if (
                previous["source"] != "render"
                or not config.render_api_key
                or not re.fullmatch(r"srv-[a-z0-9]+", service)
                or not re.fullmatch(r"dep-[a-z0-9]+", identifier)
            ):
                raise HTTPException(409, "A configured Render deployment is required")
            headers = {"Authorization": f"Bearer {config.render_api_key}"}
            data = outbound(
                "GET", f"https://api.render.com/v1/services/{service}/deploys/{identifier}", headers
            )
            provider_status = data.get("status")
            failures = {"build_failed", "update_failed", "pre_deploy_failed", "canceled"}
            status = (
                "success"
                if provider_status in {"live", "deactivated"}
                else "failed"
                if provider_status in failures
                else "building"
            )
            from datetime import datetime

            duration = ""
            if data.get("finishedAt") and data.get("createdAt"):
                try:
                    duration = str(
                        max(
                            0,
                            round(
                                (
                                    datetime.fromisoformat(data["finishedAt"])
                                    - datetime.fromisoformat(data["createdAt"])
                                ).total_seconds()
                            ),
                        )
                    )
                except ValueError:
                    pass
            service_record = outbound("GET", f"https://api.render.com/v1/services/{service}", headers)
            url = (service_record.get("serviceDetails") or {}).get("url", "")
            if not re.fullmatch(r"https://[A-Za-z0-9.-]+(?::\d+)?/?", url or ""):
                url = ""
            revision = (data.get("commit") or {}).get("id") or previous["revision"]
            changed = connection.execute(
                update(db.deployments)
                .where(
                    db.deployments.c.id == str(deployment_id),
                    db.deployments.c.team_id == team,
                    db.deployments.c.status == previous["status"],
                )
                .values(status=status, url=url, duration_seconds=duration, revision=revision)
            )
            if changed.rowcount and previous["status"] != status:
                complete(connection, team, str(deployment_id), project["name"], status, "render")
            return owned(connection, db.deployments, team, deployment_id)
        if action == "rollback" and previous["status"] != "success":
            raise HTTPException(409, "Select a successful deployment as the rollback target")
        return create_run(
            context,
            project,
            forms.Deployment(
                environment=previous["environment"], use_provider=previous["source"] == "render"
            ),
            previous,
            rollback=action == "rollback",
        )

    @app.get(root + "/integrations")
    def integrations(context: Context):
        connection, actor, team, _ = context
        connected = connection.scalar(
            select(db.integrations.c.id).where(
                db.integrations.c.team_id == team,
                db.integrations.c.user_id == actor.id,
                db.integrations.c.provider == "github",
            )
        )
        return {
            "github": bool(connected),
            "render": bool(config.render_api_key and config.render_services and not config.demo),
            "agent": bool(
                config.container_agent_url and not config.demo and config.container_agent_team_id == team
            ),
            "prometheus": bool(config.prometheus_url and team in config.prometheus_team_ids),
            "openai": bool(config.openai_api_key),
        }

    def github_token(context):
        connection, actor, team, _ = context
        row = record(
            connection,
            by_team(db.integrations, team).where(
                db.integrations.c.user_id == actor.id, db.integrations.c.provider == "github"
            ),
        )
        if not row or config.demo:
            raise HTTPException(409, "Connect an authorized GitHub token in Settings")
        return app.state.cipher.decrypt(row["ciphertext"].encode()).decode()

    @app.put(root + "/integrations/github")
    def connect_github(payload: forms.Credential, context: Context):
        connection, actor, team, role = context
        require(role, WRITERS)
        if config.demo:
            raise HTTPException(409, "Repository credentials require a configured workspace")
        account = github(payload.token, "/user")
        connection.execute(
            delete(db.integrations).where(
                db.integrations.c.team_id == team,
                db.integrations.c.user_id == actor.id,
                db.integrations.c.provider == "github",
            )
        )
        add(
            connection,
            db.integrations,
            team_id=team,
            user_id=actor.id,
            provider="github",
            ciphertext=app.state.cipher.encrypt(payload.token.encode()).decode(),
        )
        event(connection, team, actor, "github.connected", "github")
        return {"login": account.get("login", "")}

    @app.delete(root + "/integrations/github", status_code=204)
    def disconnect_github(context: Context):
        connection, actor, team, _ = context
        connection.execute(
            delete(db.integrations).where(
                db.integrations.c.team_id == team,
                db.integrations.c.user_id == actor.id,
                db.integrations.c.provider == "github",
            )
        )
        event(connection, team, actor, "github.disconnected", "github")

    @app.get(root + "/github/repositories")
    def github_repositories(context: Context):
        rows = github(
            github_token(context),
            "/user/repos?per_page=100&affiliation=owner,collaborator,organization_member",
        )
        return [
            {
                key: row.get(key)
                for key in ("name", "full_name", "html_url", "default_branch", "private", "description")
            }
            for row in rows
        ]

    @app.get(root + "/projects/{project_id}/github")
    def repository_details(project_id: UUID, context: Context):
        connection, _, team, _ = context
        project = owned(connection, db.projects, team, project_id)
        if not project["repository_url"]:
            raise HTTPException(409, "Add a GitHub repository to this project")
        repo = project["repository_url"].removeprefix("https://github.com/")
        token = github_token(context)
        branches = github(token, f"/repos/{repo}/branches?per_page=50")
        commits = github(token, f"/repos/{repo}/commits", params={"per_page": 8, "sha": project["branch"]})
        runs = github(
            token, f"/repos/{repo}/actions/runs", params={"per_page": 10, "branch": project["branch"]}
        )
        return {
            "branches": [row["name"] for row in branches],
            "commits": [
                {"sha": row["sha"], "message": redact(row["commit"]["message"][:400])} for row in commits
            ],
            "runs": [
                {key: row[key] for key in ("name", "status", "conclusion", "html_url")}
                for row in runs.get("workflow_runs", [])
            ],
        }

    @app.post(root + "/projects/{project_id}/github/dispatch")
    def dispatch(project_id: UUID, context: Context):
        connection, actor, team, role = context
        require(role, ADMINS)
        project = owned(connection, db.projects, team, project_id)
        if not project["repository_url"] or not re.fullmatch(
            r"[A-Za-z0-9_.-]+\.ya?ml", config.github_workflow
        ):
            raise HTTPException(409, "Configure an approved workflow filename and a project repository")
        repo = project["repository_url"].removeprefix("https://github.com/")
        github(
            github_token(context),
            f"/repos/{repo}/actions/workflows/{config.github_workflow}/dispatches",
            "POST",
            json={"ref": project["branch"]},
        )
        event(connection, team, actor, "github.workflow_dispatched", str(project_id))
        return {"status": "dispatched"}

    @app.post("/api/webhooks/github", status_code=202)
    async def webhook(request: Request):
        if not config.github_webhook_secret or config.demo:
            raise HTTPException(404)
        body = bytearray()
        async for chunk in request.stream():
            body.extend(chunk)
            if len(body) > 1_048_576:
                raise HTTPException(413, "Request is too large")
        expected = (
            "sha256=" + hmac.new(config.github_webhook_secret.encode(), body, hashlib.sha256).hexdigest()
        )
        if not hmac.compare_digest(expected, request.headers.get("X-Hub-Signature-256", "")):
            raise HTTPException(401, "Invalid webhook signature")
        return {"status": "verified"}

    @app.get(root + "/monitoring")
    def monitoring(context: Context):
        connection, _, team, _ = context
        if config.demo:
            table = db.datasets["metrics"]
            return {
                "source": "simulation",
                "series": records(connection, by_team(table, team).order_by(table.c.created_at)),
            }
        if not config.prometheus_url or team not in config.prometheus_team_ids:
            return {"source": "unconfigured", "series": []}
        queries = {
            "requests": "sum(rate(jebicloudops_http_requests_total[5m]))",
            "error": '100 * (sum(rate(jebicloudops_http_requests_total{status=~"5.."}[5m])) or vector(0))'
            " / clamp_min(sum(rate(jebicloudops_http_requests_total[5m])), 0.000001)",
            "latency": "histogram_quantile(0.95, sum by (le) (rate(jebicloudops_http_duration_seconds_bucket[5m]))) * 1000",
            "uptime": "avg(up) * 100",
        }
        require(context[3], ADMINS)
        snapshot = {}
        for key, expression in queries.items():
            reply = outbound(
                "GET", config.prometheus_url.rstrip("/") + "/api/v1/query", params={"query": expression}
            )
            result = reply.get("data", {}).get("result", [])
            if result and result[0]["value"][1] not in {"NaN", "+Inf", "-Inf"}:
                snapshot[key] = round(float(result[0]["value"][1]), 3)
        return {"source": "platform telemetry", "series": [{"name": "Current", "data": snapshot}]}

    @app.post(root + "/containers/{container_id}/{action}")
    def container_action(container_id: UUID, action: Literal["start", "stop"], context: Context):
        connection, actor, team, role = context
        require(role, ADMINS)
        if not config.demo:
            if not config.container_agent_url or team != config.container_agent_team_id:
                raise HTTPException(409, "The local container agent is unavailable")
            from .inventory import agent_inventory, agent_request

            matched = next((row for row in agent_inventory(config) if row["id"] == str(container_id)), None)
            if not matched:
                raise HTTPException(404, "Container not found")
            result = agent_request(config, f"/containers/{matched['name']}/{action}", "POST")
            event(connection, team, actor, f"container.{action}", matched["name"])
            return result
        model = db.datasets["containers"]
        container = owned(connection, model, team, container_id)
        updated = dict(container["data"], status="Running" if action == "start" else "Stopped")
        connection.execute(
            update(model).where(model.c.id == str(container_id), model.c.team_id == team).values(data=updated)
        )
        event(connection, team, actor, f"container.{action}", container["name"])
        return {"status": updated["status"]}

    @app.get(root + "/containers/{container_id}/logs")
    def container_logs(container_id: UUID, context: Context):
        connection, _, team, role = context
        require(role, ADMINS)
        if config.demo or not config.container_agent_url or team != config.container_agent_team_id:
            raise HTTPException(404, "Container log streaming is unavailable")
        from .inventory import agent_inventory, agent_request

        matched = next((row for row in agent_inventory(config) if row["id"] == str(container_id)), None)
        if not matched:
            raise HTTPException(404, "Container not found")
        result = agent_request(config, f"/containers/{matched['name']}/logs")
        log = result["log"]
        for ciphertext in connection.scalars(
            select(db.variables.c.ciphertext).where(db.variables.c.team_id == team)
        ):
            value = app.state.cipher.decrypt(ciphertext.encode()).decode()
            if value:
                log = log.replace(value, "[REDACTED]")
        return {"log": redact(log)}

    @app.get(root + "/databases")
    def databases(context: Context):
        connection, _, team, _ = context
        columns = [column for column in db.databases.c if column.name != "ciphertext"]
        return records(connection, select(*columns).where(db.databases.c.team_id == team))

    @app.post(root + "/databases", status_code=201)
    def add_database(payload: forms.Database, context: Context):
        connection, actor, team, role = context
        require(role, ADMINS)
        identifier = add(
            connection,
            db.databases,
            team_id=team,
            name=payload.name,
            host="Local demo store" if config.demo else "Configured Supabase PostgreSQL",
            status="Unknown",
            ciphertext="",
        )
        event(connection, team, actor, "database.registered", identifier)
        return {"id": identifier}

    @app.post(root + "/databases/{database_id}/test")
    def test_database(database_id: UUID, context: Context):
        connection, _, team, role = context
        require(role, ADMINS)
        owned(connection, db.databases, team, database_id)
        connection.execute(text("select 1"))
        connection.execute(
            update(db.databases)
            .where(db.databases.c.id == str(database_id), db.databases.c.team_id == team)
            .values(status="Healthy")
        )
        return {"status": "Healthy"}

    @app.delete(root + "/databases/{database_id}", status_code=204)
    def remove_database(database_id: UUID, context: Context):
        connection, actor, team, role = context
        require(role, ADMINS)
        owned(connection, db.databases, team, database_id)
        connection.execute(
            delete(db.databases).where(db.databases.c.id == str(database_id), db.databases.c.team_id == team)
        )
        event(connection, team, actor, "database.removed", str(database_id))

    @app.put(root + "/budget")
    def set_budget(payload: forms.Budget, context: Context):
        connection, actor, team, role = context
        require(role, ADMINS)
        model = db.datasets["cost_records"]
        connection.execute(delete(model).where(model.c.team_id == team, model.c.name == "Monthly budget"))
        add(
            connection,
            model,
            team_id=team,
            name="Monthly budget",
            data={"amount": payload.monthly, "source": "budget"},
        )
        estimated = sum(
            row["data"].get("amount", 0)
            for row in records(connection, by_team(model, team))
            if row["data"].get("source") == "estimate"
        )
        if estimated > payload.monthly:
            notify_members(connection, team, "Estimated monthly cost exceeds the workspace budget", "warning")
        event(connection, team, actor, "budget.updated", "Monthly budget")
        return {"monthly": payload.monthly}

    @app.post(root + "/assistant")
    def assistant(payload: forms.Assistant, context: Context):
        guidance = GUIDANCE[payload.topic]
        if payload.external and config.openai_api_key:
            try:
                reply = outbound(
                    "POST",
                    "https://api.openai.com/v1/responses",
                    headers={"Authorization": f"Bearer {config.openai_api_key}"},
                    json={
                        "model": config.openai_model,
                        "store": False,
                        "max_output_tokens": 350,
                        "input": "Provide a short defensive DevOps checklist for "
                        + payload.topic
                        + ". "
                        + guidance,
                    },
                )
                answer = "\n".join(
                    piece["text"]
                    for item in reply.get("output", [])
                    for piece in item.get("content", [])
                    if piece.get("type") == "output_text"
                )
                if answer:
                    return {"source": "OpenAI (topic only)", "answer": redact(answer)}
            except HTTPException:
                pass
        details = redact(payload.message).lower()
        signals = {
            "lockfile": "Regenerate and commit the lockfile using the same package manager as CI.",
            "oomkilled": "Check container memory limits and inspect historical peak allocation.",
            "permission denied": "Check file ownership, the runtime user and scoped provider permissions.",
            "timeout": "Check upstream health and compare timeout settings across each request hop.",
        }
        match = next((tip for marker, tip in signals.items() if marker in details), "")
        return {"source": "Local rules", "answer": f"{match}\n\n{guidance}".strip()}
