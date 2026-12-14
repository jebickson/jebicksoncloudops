import asyncio
from contextlib import asynccontextmanager, suppress
from datetime import timedelta
from hashlib import sha256
from secrets import token_urlsafe
from time import perf_counter
from typing import Annotated
from uuid import UUID

from cryptography.fernet import Fernet
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import CollectorRegistry, Counter, Histogram, generate_latest
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from . import schemas as forms
from . import store as db
from .auth import router as auth_router
from .config import Settings
from .demo import add, seed
from .readiness import Readiness
from .security import Actor, RateLimiter, check_token, get_actor, redact

WRITERS = {"owner", "admin", "developer"}
ADMINS = {"owner", "admin"}


def records(connection, statement):
    return [dict(row) for row in connection.execute(statement).mappings()]


def record(connection, statement):
    row = connection.execute(statement).mappings().first()
    return dict(row) if row else None


def by_team(table, team_id):
    return select(table).where(table.c.team_id == team_id)


def owned(connection, table, team_id, identifier):
    item = record(connection, by_team(table, team_id).where(table.c.id == str(identifier)))
    if not item:
        raise HTTPException(404, "Resource not found")
    return item


def event(connection, team, actor, action, resource):
    db.scope_team(connection, team)
    add(connection, db.audit, team_id=team, actor_id=actor.id, action=action, resource=redact(resource))


def new_team(connection, user_id, name):
    team_id = add(connection, db.teams, name=name)
    add(connection, db.members, team_id=team_id, user_id=user_id, role="owner")
    return team_id


ActorDependency = Annotated[Actor, Depends(get_actor)]


def workspace(request: Request, actor: ActorDependency):
    state = request.app.state
    with state.engine.connect() as connection:
        if connection.scalar(select(db.profiles.c.id).where(db.profiles.c.id == actor.id)):
            return actor
    with state.engine.begin() as connection:
        insert_profile = sqlite_insert if connection.dialect.name == "sqlite" else pg_insert
        created = connection.execute(
            insert_profile(db.profiles)
            .values(
                id=actor.id,
                display_name="Jebickson" if state.settings.demo else "Developer",
                preferences={"theme": "dark", "notifications": True},
            )
            .on_conflict_do_nothing(index_elements=[db.profiles.c.id])
        )
        if created.rowcount:
            team_id = new_team(
                connection, actor.id, "Jebickson’s workspace" if state.settings.demo else "Personal workspace"
            )
            if state.settings.demo:
                seed(connection, team_id, actor.id)
        return actor


def transaction(request: Request, actor: Annotated[Actor, Depends(workspace)]):
    with request.app.state.engine.begin() as connection:
        yield connection, actor


Session = Annotated[tuple, Depends(transaction, scope="function")]


def team_context(team_id: UUID, session: Session):
    connection, actor = session
    team = str(team_id)
    role = connection.scalar(
        select(db.members.c.role).where(
            db.members.c.team_id == team,
            db.members.c.user_id == actor.id,
        )
    )
    if not role:
        raise HTTPException(404, "Workspace not found")
    db.scope_team(connection, team)
    return connection, actor, team, role


Context = Annotated[tuple, Depends(team_context)]


def require(role, allowed):
    if role not in allowed:
        raise HTTPException(403, "Your workspace role does not allow this action")


def create_app(settings: Settings | None = None):
    config = settings or Settings()

    @asynccontextmanager
    async def lifespan(app):
        engine = db.make_engine(config)
        app.state.engine = engine
        app.state.readiness = Readiness()
        if config.demo:
            await app.state.readiness.check(engine)
        monitor = asyncio.create_task(app.state.readiness.monitor(engine))
        try:
            yield
        finally:
            monitor.cancel()
            with suppress(asyncio.CancelledError):
                await monitor
            engine.dispose()

    app = FastAPI(title="JebiCloudOps API", version="1.0.0", lifespan=lifespan)
    app.state.settings = config
    app.state.cipher = Fernet(
        config.secret_encryption_key.encode() if config.secret_encryption_key else Fernet.generate_key()
    )
    limiter = RateLimiter(config.redis_url)
    app.state.rate_limiter = limiter
    app.include_router(auth_router)
    registry = CollectorRegistry()
    counter = Counter(
        "jebicloudops_http_requests_total", "API requests", ["method", "status"], registry=registry
    )
    latency = Histogram(
        "jebicloudops_http_duration_seconds", "API response time", ["method"], registry=registry
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.middleware("http")
    async def request_limits(request, call_next):
        start = perf_counter()
        method = request.method
        if request.url.path.startswith("/api/"):
            address = request.client.host if request.client else "unknown"
            auth = request.url.path.startswith("/api/auth/")
            limit = 240 if method in {"GET", "OPTIONS"} else (45 if auth else 50)
            if not await run_in_threadpool(limiter.allow, f"{auth}:{method}:{address}", limit):
                return JSONResponse({"detail": "Rate limit exceeded"}, 429, headers={"Retry-After": "60"})
            if (
                method not in {"GET", "HEAD", "OPTIONS"}
                and request.url.path != "/api/webhooks/github"
                and request.headers.get("origin") not in config.origins
            ):
                return JSONResponse({"detail": "This request must come from an approved origin"}, 403)
            length = request.headers.get("content-length", "0")
            if length.isdecimal() and int(length) > 1_048_576:
                return JSONResponse({"detail": "Request is too large"}, 413)
        response = await call_next(request)
        counter.labels(method, str(response.status_code)).inc()
        latency.labels(method).observe(perf_counter() - start)
        response.headers["X-Content-Type-Options"] = "nosniff"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_, exc):
        fields = [".".join(map(str, issue["loc"][1:])) for issue in exc.errors()]
        return JSONResponse({"detail": "Check the following fields: " + ", ".join(fields)}, 422)

    @app.exception_handler(IntegrityError)
    async def conflict(_, __):
        return JSONResponse({"detail": "A matching record already exists or the workspace changed"}, 409)

    @app.exception_handler(SQLAlchemyError)
    async def database_error(_, __):
        return JSONResponse({"detail": "Workspace storage is temporarily unavailable"}, 503)

    @app.get("/health")
    async def health(response: Response):
        response.headers["Cache-Control"] = "no-store"
        return {"status": "ok", "mode": config.app_mode}

    @app.get("/readyz")
    async def ready(request: Request):
        available = request.app.state.readiness.ready
        return JSONResponse(
            {"status": "ready" if available else "unavailable", "mode": config.app_mode},
            status_code=200 if available else 503, headers={"Cache-Control": "no-store"},
        )

    @app.get("/metrics", include_in_schema=False)
    def metrics(request: Request):
        if not config.demo and not check_token(
            config.metrics_token, request.headers.get("authorization", "").removeprefix("Bearer ")
        ):
            raise HTTPException(404)
        return Response(generate_latest(registry), media_type="text/plain; version=0.0.4")

    @app.get("/api/me")
    def profile(session: Session):
        connection, actor = session
        result = record(connection, select(db.profiles).where(db.profiles.c.id == actor.id))
        return dict(result, email=actor.email, demo=config.demo)

    @app.put("/api/me")
    def update_profile(payload: forms.Profile, session: Session):
        connection, actor = session
        connection.execute(
            update(db.profiles)
            .where(db.profiles.c.id == actor.id)
            .values(
                display_name=payload.display_name,
                preferences={"theme": payload.theme, "notifications": payload.notifications},
            )
        )
        return profile(session)

    @app.get("/api/teams")
    def teams(session: Session):
        connection, actor = session
        return records(
            connection,
            select(db.teams, db.members.c.role)
            .join(
                db.members,
                db.members.c.team_id == db.teams.c.id,
            )
            .where(db.members.c.user_id == actor.id)
            .order_by(db.teams.c.created_at, db.teams.c.id),
        )

    @app.post("/api/teams", status_code=201)
    def create_team(payload: forms.Team, session: Session):
        connection, actor = session
        identifier = new_team(connection, actor.id, payload.name)
        event(connection, identifier, actor, "team.created", payload.name)
        return {"id": identifier}

    @app.post("/api/invitations/accept")
    def accept_invitation(payload: forms.AcceptInvite, session: Session):
        connection, actor = session
        invite = record(
            connection,
            select(db.invites)
            .where(
                db.invites.c.token_hash == sha256(payload.token.encode()).hexdigest(),
                db.invites.c.expires_at > db.utcnow(),
            )
            .with_for_update(),
        )
        if not invite or (
            not config.demo
            and (not actor.email_verified or invite["email"].casefold() != actor.email.casefold())
        ):
            raise HTTPException(404, "Invitation invalid or expired")
        matching_member = select(db.members.c.id).where(
            db.members.c.team_id == invite["team_id"], db.members.c.user_id == actor.id
        )
        if not connection.scalar(matching_member):
            add(connection, db.members, team_id=invite["team_id"], user_id=actor.id, role=invite["role"])
            event(connection, invite["team_id"], actor, "team.joined", invite["role"])
        connection.execute(delete(db.invites).where(db.invites.c.id == invite["id"]))
        return {"id": invite["team_id"]}

    @app.get("/api/teams/{team_id}/members")
    def members(context: Context):
        connection, _, team, _ = context
        return records(
            connection,
            select(db.members.c.id, db.members.c.role, db.profiles.c.display_name)
            .join(
                db.profiles,
                db.profiles.c.id == db.members.c.user_id,
            )
            .where(db.members.c.team_id == team),
        )

    @app.post("/api/teams/{team_id}/invitations", status_code=201)
    def invite_member(payload: forms.Invite, context: Context):
        connection, actor, team, role = context
        require(role, ADMINS)
        if payload.role == "admin":
            require(role, {"owner"})
        token = token_urlsafe(32)
        add(
            connection,
            db.invites,
            team_id=team,
            email=payload.email,
            role=payload.role,
            token_hash=sha256(token.encode()).hexdigest(),
            expires_at=db.utcnow() + timedelta(days=2),
        )
        event(connection, team, actor, "team.invited", payload.role)
        return {"token": token}

    @app.put("/api/teams/{team_id}/members/{member_id}")
    def update_member(member_id: UUID, payload: forms.MemberRole, context: Context):
        connection, actor, team, role = context
        require(role, ADMINS)
        member = owned(connection, db.members, team, member_id)
        if member["role"] == "owner" or member["user_id"] == actor.id:
            raise HTTPException(403, "This member’s role is protected")
        if member["role"] == "admin" or payload.role == "admin":
            require(role, {"owner"})
        connection.execute(
            update(db.members)
            .where(db.members.c.team_id == team, db.members.c.id == str(member_id))
            .values(role=payload.role)
        )
        event(connection, team, actor, "team.role_updated", str(member_id))
        return {"role": payload.role}

    @app.delete("/api/teams/{team_id}/members/{member_id}", status_code=204)
    def remove_member(member_id: UUID, context: Context):
        connection, actor, team, role = context
        require(role, ADMINS)
        member = owned(connection, db.members, team, member_id)
        if member["role"] == "owner" or member["user_id"] == actor.id:
            raise HTTPException(403, "This member is protected")
        if member["role"] == "admin":
            require(role, {"owner"})
        connection.execute(
            delete(db.members).where(db.members.c.team_id == team, db.members.c.id == str(member_id))
        )
        connection.execute(
            delete(db.integrations).where(
                db.integrations.c.team_id == team, db.integrations.c.user_id == member["user_id"]
            )
        )
        event(connection, team, actor, "team.member_removed", str(member_id))

    @app.get("/api/teams/{team_id}/projects")
    def projects(context: Context):
        connection, _, team, _ = context
        return records(connection, by_team(db.projects, team).order_by(db.projects.c.created_at.desc()))

    @app.post("/api/teams/{team_id}/projects", status_code=201)
    def create_project(payload: forms.Project, context: Context):
        connection, actor, team, role = context
        require(role, WRITERS)
        identifier = add(connection, db.projects, team_id=team, **payload.model_dump())
        event(connection, team, actor, "project.created", identifier)
        return owned(connection, db.projects, team, identifier)

    @app.get("/api/teams/{team_id}/projects/{project_id}")
    def project(project_id: UUID, context: Context):
        connection, _, team, _ = context
        result = owned(connection, db.projects, team, project_id)
        result["activity"] = records(
            connection,
            by_team(db.audit, team)
            .where(db.audit.c.resource == str(project_id))
            .order_by(db.audit.c.created_at.desc())
            .limit(30),
        )
        return result

    @app.put("/api/teams/{team_id}/projects/{project_id}")
    def edit_project(project_id: UUID, payload: forms.Project, context: Context):
        connection, actor, team, role = context
        require(role, WRITERS)
        owned(connection, db.projects, team, project_id)
        connection.execute(
            update(db.projects)
            .where(db.projects.c.id == str(project_id), db.projects.c.team_id == team)
            .values(**payload.model_dump())
        )
        event(connection, team, actor, "project.updated", str(project_id))
        return project(project_id, context)

    @app.delete("/api/teams/{team_id}/projects/{project_id}", status_code=204)
    def remove_project(project_id: UUID, context: Context):
        connection, actor, team, role = context
        require(role, ADMINS)
        owned(connection, db.projects, team, project_id)
        connection.execute(
            delete(db.projects).where(db.projects.c.id == str(project_id), db.projects.c.team_id == team)
        )
        event(connection, team, actor, "project.deleted", str(project_id))

    @app.get("/api/teams/{team_id}/overview")
    def overview(context: Context):
        connection, _, team, _ = context
        status = dict(
            connection.execute(
                select(db.deployments.c.status, func.count())
                .where(
                    db.deployments.c.team_id == team,
                )
                .group_by(db.deployments.c.status)
            ).all()
        )
        project_count = connection.scalar(
            select(func.count()).select_from(db.projects).where(db.projects.c.team_id == team)
        )
        recent = records(
            connection, by_team(db.deployments, team).order_by(db.deployments.c.created_at.desc()).limit(6)
        )
        activity = records(
            connection, by_team(db.audit, team).order_by(db.audit.c.created_at.desc()).limit(5)
        )
        metric_table = db.datasets["metrics"]
        metric_rows = records(
            connection, by_team(metric_table, team).order_by(metric_table.c.created_at).limit(120)
        )
        offsets = {day: 0 for day in range(7)}
        now = db.utcnow()
        dates = connection.execute(
            select(db.deployments.c.created_at).where(
                db.deployments.c.team_id == team,
                db.deployments.c.created_at >= now - timedelta(days=7),
            )
        ).scalars()
        for date in dates:
            offset = (now.date() - date.date()).days
            if offset in offsets:
                offsets[offset] += 1
        frequency = [
            {"name": (now - timedelta(days=offset)).strftime("%a"), "count": offsets[offset]}
            for offset in reversed(offsets)
        ]
        return {
            "projects": project_count,
            "status": status,
            "recent": recent,
            "activity": activity,
            "metrics": metric_rows,
            "frequency": frequency,
            "demo": config.demo,
        }

    @app.get("/api/teams/{team_id}/logs")
    def logs(
        context: Context,
        q: str = Query("", max_length=100),
        severity: forms.Severity | None = None,
        deployment: UUID | None = None,
    ):
        connection, _, team, _ = context
        statement = by_team(db.logs, team)
        if deployment:
            owned(connection, db.deployments, team, deployment)
            statement = statement.where(db.logs.c.deployment_id == str(deployment))
        if severity:
            statement = statement.where(db.logs.c.severity == severity)
        if q:
            statement = statement.where(db.logs.c.message.icontains(q, autoescape=True))
        rows = records(connection, statement.order_by(db.logs.c.created_at.desc()).limit(500))
        return [dict(row, message=redact(row["message"])) for row in rows]

    @app.get("/api/teams/{team_id}/variables")
    def variables(context: Context):
        connection, _, team, _ = context
        columns = [column for column in db.variables.c if column.name != "ciphertext"]
        return records(
            connection, select(*columns).where(db.variables.c.team_id == team).order_by(db.variables.c.name)
        )

    @app.post("/api/teams/{team_id}/variables/{project_id}", status_code=201)
    def create_variable(project_id: UUID, payload: forms.Variable, context: Context):
        connection, actor, team, role = context
        require(role, ADMINS)
        owned(connection, db.projects, team, project_id)
        encrypted = app.state.cipher.encrypt(payload.value.encode()).decode()
        identifier = add(
            connection,
            db.variables,
            team_id=team,
            project_id=str(project_id),
            name=payload.name,
            environment=payload.environment,
            ciphertext=encrypted,
        )
        event(connection, team, actor, "variable.created", str(project_id))
        return {"id": identifier}

    @app.put("/api/teams/{team_id}/variable/{variable_id}")
    def edit_variable(variable_id: UUID, payload: forms.Variable, context: Context):
        connection, actor, team, role = context
        require(role, ADMINS)
        variable = owned(connection, db.variables, team, variable_id)
        connection.execute(
            update(db.variables)
            .where(db.variables.c.id == str(variable_id), db.variables.c.team_id == team)
            .values(
                name=payload.name,
                environment=payload.environment,
                ciphertext=app.state.cipher.encrypt(payload.value.encode()).decode(),
            )
        )
        event(connection, team, actor, "variable.updated", variable["project_id"])
        return {"id": str(variable_id)}

    @app.delete("/api/teams/{team_id}/variable/{variable_id}", status_code=204)
    def remove_variable(variable_id: UUID, context: Context):
        connection, actor, team, role = context
        require(role, ADMINS)
        variable = owned(connection, db.variables, team, variable_id)
        connection.execute(
            delete(db.variables).where(db.variables.c.id == str(variable_id), db.variables.c.team_id == team)
        )
        event(connection, team, actor, "variable.deleted", variable["project_id"])

    @app.get("/api/teams/{team_id}/notifications")
    def notifications(context: Context):
        connection, actor, team, _ = context
        return records(
            connection,
            by_team(db.notifications, team)
            .where(db.notifications.c.user_id == actor.id)
            .order_by(db.notifications.c.created_at.desc())
            .limit(100),
        )

    @app.put("/api/teams/{team_id}/notifications/read")
    def read_notifications(context: Context):
        connection, actor, team, _ = context
        connection.execute(
            update(db.notifications)
            .where(
                db.notifications.c.team_id == team,
                db.notifications.c.user_id == actor.id,
            )
            .values(read=True)
        )
        return {"status": "read"}

    @app.get("/api/teams/{team_id}/audit")
    def audit(context: Context):
        connection, _, team, role = context
        require(role, ADMINS)
        return records(connection, by_team(db.audit, team).order_by(db.audit.c.created_at.desc()).limit(100))

    @app.get("/api/teams/{team_id}/data/{dataset}")
    def datasets(dataset: str, context: Context):
        connection, _, team, _ = context
        if (
            not config.demo
            and dataset == "containers"
            and team == config.container_agent_team_id
            and config.container_agent_url
        ):
            from .inventory import agent_inventory

            return agent_inventory(config)
        if not config.demo and dataset == "clusters" and team == config.kubernetes_team_id:
            from .inventory import kubernetes_inventory

            return kubernetes_inventory(config.kubernetes_namespace)
        model = db.datasets.get(dataset)
        if model is None:
            raise HTTPException(404, "Dataset not found")
        return records(connection, by_team(model, team).order_by(model.c.created_at).limit(150))

    from .operations import register

    register(app, config)
    return app


app = create_app()
