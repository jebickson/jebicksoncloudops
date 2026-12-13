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
    func,
)

metadata = MetaData()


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


profiles = table(
    "profiles",
    Column("display_name", String(100), nullable=False),
    Column("preferences", JSON, nullable=False),
)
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
        from sqlalchemy import event

        @event.listens_for(engine, "connect")
        def enforce_foreign_keys(connection, _):
            connection.execute("PRAGMA foreign_keys=ON")

        metadata.create_all(engine)
        return engine
    url = settings.database_url.replace("postgres://", "postgresql://", 1)
    url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        connect_args={"connect_timeout": 5, "prepare_threshold": None},
    )
