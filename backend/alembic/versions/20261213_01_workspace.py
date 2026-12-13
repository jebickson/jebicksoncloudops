"""Install the PostgreSQL workspace and account schema without discarding stored data."""

from pathlib import Path

from alembic import context, op

revision = "20261213_01"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    directory = Path(__file__).parent
    for script in ("workspace.sql", "identity.sql", "isolation.sql", "runtime.sql"):
        sql = (directory / script).read_text(encoding="utf-8")
        if context.is_offline_mode():
            context.static_output(sql)
        else:
            op.get_bind().exec_driver_sql(sql, execution_options={"no_parameters": True})


def downgrade():
    raise RuntimeError("This baseline is forward-only. Restore a database backup for a full rollback.")
