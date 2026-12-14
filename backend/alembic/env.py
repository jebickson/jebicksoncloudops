from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import create_engine, pool, text

from alembic import context
from app.config import postgres_url
from app.store import metadata


class MigrationSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore", hide_input_in_errors=True)
    database_url: str = ""
    direct_database_url: str = ""


def run():
    settings = MigrationSettings()
    raw = settings.direct_database_url or settings.database_url
    if not raw:
        raise RuntimeError("Set DIRECT_DATABASE_URL to the Neon direct connection string")
    url = postgres_url(raw, direct=True)
    if context.is_offline_mode():
        context.configure(dialect_name="postgresql", target_metadata=metadata, literal_binds=True)
        with context.begin_transaction():
            context.run_migrations()
        return
    engine = create_engine(
        url, poolclass=pool.NullPool, connect_args={"connect_timeout": 12, "prepare_threshold": None}
    )
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql("SET LOCAL lock_timeout = '5s'")
            connection.exec_driver_sql("SET LOCAL statement_timeout = '2min'")
            # Serialize deploys against the same database and keep the lock through revision stamping.
            connection.execute(text("select pg_advisory_xact_lock(1132689441)"))
            context.configure(connection=connection, target_metadata=metadata, transaction_per_migration=False)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


run()
