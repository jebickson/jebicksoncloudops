from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Index,
    MetaData,
    String,
    Table,
    Text,
    Uuid,
    create_engine,
    event,
    func,
    text,
)
from sqlalchemy.exc import OperationalError

from .config import postgres_url

metadata = MetaData()


class DatabaseRoleError(RuntimeError):
    pass


def utcnow():
    return datetime.now(UTC)


def new_id():
    return str(uuid4())


def identifier(name="id", target=None, **options):
    key = [ForeignKey(target, ondelete="CASCADE")] if target else []
    return Column(name, Uuid(as_uuid=False), *key, **options)


def table(name, *columns):
    return Table(
        name,
        metadata,
        identifier(primary_key=True),
        *columns,
        Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
        Column(
            "updated_at",
            DateTime(timezone=True),
            nullable=False,
            server_default=func.now(),
            onupdate=func.now(),
        ),
    )


users = table(
    "users",
    Column("email", String(254), unique=True),
    Column("password_hash", Text),
    Column("email_verified_at", DateTime(timezone=True)),
    Column("github_id", String(40), unique=True),
)
auth_sessions = table(
    "auth_sessions",
    identifier("user_id", "users.id", nullable=False),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    Column("revoked_at", DateTime(timezone=True)),
)
Index("auth_sessions_user_idx", auth_sessions.c.user_id)
Index("auth_sessions_expiry_idx", auth_sessions.c.expires_at)
refresh_tokens = table(
    "refresh_tokens",
    identifier("session_id", "auth_sessions.id", nullable=False),
    Column("token_hash", String(64), nullable=False, unique=True),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    Column("used_at", DateTime(timezone=True)),
)
Index("refresh_tokens_session_idx", refresh_tokens.c.session_id)


def action_tokens(name):
    model = table(
        name,
        identifier("user_id", "users.id", nullable=False),
        Column("token_hash", String(64), nullable=False, unique=True),
        Column("expires_at", DateTime(timezone=True), nullable=False),
        Column("used_at", DateTime(timezone=True)),
    )
    Index(f"{name}_user_idx", model.c.user_id)
    Index(f"{name}_expiry_idx", model.c.expires_at)
    return model


password_reset_tokens = action_tokens("password_reset_tokens")
email_verification_tokens = action_tokens("email_verification_tokens")
profiles = table(
    "profiles",
    Column("display_name", String(100), nullable=False),
    Column("preferences", JSON, nullable=False),
)
# Existing SQLite demo files keep their profile rows. PostgreSQL adds this FK in Alembic.
teams = table("teams", Column("name", String(100), nullable=False))
members = table(
    "team_members",
    identifier("team_id", "teams.id", nullable=False),
    identifier("user_id", "profiles.id", nullable=False),
    Column("role", String(20), nullable=False),
)
Index("team_members_unique", members.c.team_id, members.c.user_id, unique=True)
Index("team_members_user", members.c.user_id)


def team_table(name, *columns):
    model = table(name, identifier("team_id", "teams.id", nullable=False), *columns)
    Index(f"{name}_team_idx", model.c.team_id)
    return model


projects = team_table(
    "projects",
    Column("name", String(100), nullable=False),
    Column("description", Text, nullable=False),
    Column("repository_url", String(250), nullable=False),
    Column("framework", String(30), nullable=False),
    Column("branch", String(100), nullable=False),
    Column("build_command", String(250), nullable=False),
    Column("start_command", String(250), nullable=False),
    Column("environment", String(20), nullable=False),
)
deployments = team_table(
    "deployments",
    identifier("project_id", "projects.id", nullable=False),
    Column("name", String(100), nullable=False),
    Column("environment", String(20), nullable=False),
    Column("status", String(30), nullable=False),
    Column("source", String(20), nullable=False),
    Column("revision", String(100), nullable=False),
    Column("url", String(500), nullable=False),
    Column("provider_id", String(100), nullable=False),
    Column("duration_seconds", String(20), nullable=False),
)
Index("deployments_project_idx", deployments.c.project_id)
logs = team_table(
    "deployment_logs",
    identifier("deployment_id", "deployments.id", nullable=True),
    Column("severity", String(15), nullable=False),
    Column("message", Text, nullable=False),
    Column("source", String(100), nullable=False),
)
Index("deployment_logs_deployment_idx", logs.c.deployment_id)
variables = team_table(
    "environment_variables",
    identifier("project_id", "projects.id", nullable=False),
    Column("name", String(100), nullable=False),
    Column("environment", String(20), nullable=False),
    Column("ciphertext", Text, nullable=False),
)
Index(
    "environment_variables_unique",
    variables.c.project_id,
    variables.c.environment,
    variables.c.name,
    unique=True,
)
notifications = team_table(
    "notifications",
    identifier("user_id", "profiles.id", nullable=False),
    Column("message", Text, nullable=False),
    Column("severity", String(15), nullable=False),
    Column("read", Boolean, nullable=False),
)
Index("notifications_user", notifications.c.user_id)
audit = team_table(
    "audit_logs",
    identifier("actor_id", "profiles.id", nullable=False),
    Column("action", String(60), nullable=False),
    Column("resource", String(100), nullable=False),
)
invites = team_table(
    "team_invites",
    Column("email", String(250), nullable=False),
    Column("role", String(20), nullable=False),
    Column("token_hash", String(64), nullable=False, unique=True),
    Column("expires_at", DateTime(timezone=True), nullable=False),
)
integrations = team_table(
    "integrations",
    identifier("user_id", "profiles.id", nullable=False),
    Column("provider", String(25), nullable=False),
    Column("ciphertext", Text, nullable=False),
)
Index(
    "integrations_unique",
    integrations.c.team_id,
    integrations.c.user_id,
    integrations.c.provider,
    unique=True,
)
databases = team_table(
    "database_connections",
    Column("name", String(100), nullable=False),
    Column("host", String(250), nullable=False),
    Column("status", String(20), nullable=False),
    Column("ciphertext", Text, nullable=False),
)
datasets = {
    name: team_table(name, Column("name", String(100), nullable=False), Column("data", JSON, nullable=False))
    for name in (
        "repositories",
        "containers",
        "clusters",
        "pipelines",
        "pipeline_runs",
        "metrics",
        "cost_records",
        "security_reports",
    )
}


def make_engine(settings):
    if settings.demo:
        engine = create_engine(
            settings.demo_database_url, connect_args={"check_same_thread": False, "timeout": 15}
        )

        @event.listens_for(engine, "connect")
        def enforce_foreign_keys(connection, _):
            connection.execute("PRAGMA foreign_keys=ON")

        metadata.create_all(engine)
        return engine
    engine = create_engine(
        postgres_url(settings.database_url),
        pool_pre_ping=True,
        pool_size=3,
        max_overflow=2,
        pool_timeout=2,
        pool_recycle=300,
        pool_use_lifo=True,
        hide_parameters=True,
        connect_args={"connect_timeout": 4, "prepare_threshold": None, "tcp_user_timeout": 8000},
    )

    @event.listens_for(engine, "connect")
    def require_scoped_role(driver_connection, _):
        with driver_connection.cursor() as cursor:
            cursor.execute("SET LOCAL statement_timeout = '4s'")
            cursor.execute("select row_security_active('public.projects'::regclass)")
            if not cursor.fetchone()[0]:
                raise OperationalError(
                    None, None, DatabaseRoleError("The API database role must enforce workspace RLS")
                )
        driver_connection.commit()

    @event.listens_for(engine, "begin")
    def limit_transaction(connection):
        connection.exec_driver_sql("SET LOCAL statement_timeout = '5s'")
        connection.exec_driver_sql("SET LOCAL lock_timeout = '2s'")

    return engine


def verify_readiness(engine):
    with engine.connect() as connection:
        if connection.dialect.name == "postgresql":
            # Resolve the tables and check the runtime role's read grants without reading account data.
            connection.exec_driver_sql(
                "SELECT 1 FROM public.users, public.auth_sessions, public.refresh_tokens, "
                "public.password_reset_tokens, public.email_verification_tokens, public.profiles, "
                "public.teams, public.team_members, public.projects WHERE false"
            )
        else:
            connection.exec_driver_sql("SELECT 1")


def scope_team(connection, team_id):
    if connection.dialect.name == "postgresql":
        connection.execute(
            text("select set_config('jebicloudops.team_id', :team_id, true)"), {"team_id": team_id}
        )
