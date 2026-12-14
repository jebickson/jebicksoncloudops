import asyncio
import logging
from time import monotonic

from sqlalchemy.exc import DBAPIError, SQLAlchemyError, TimeoutError
from starlette.concurrency import run_in_threadpool

from .store import DatabaseRoleError, verify_readiness

logger = logging.getLogger("uvicorn.error")
INTERVAL = 8
MAX_SAMPLE_AGE = 20


class Readiness:
    def __init__(self):
        self.outcome = "checking"
        self.checked_at = 0.0

    @property
    def ready(self):
        return self.outcome == "ready" and monotonic() - self.checked_at < MAX_SAMPLE_AGE

    async def check(self, engine):
        try:
            await run_in_threadpool(verify_readiness, engine)
            outcome = "ready"
        except SQLAlchemyError as exc:
            outcome = diagnose(exc)
        if outcome != self.outcome:
            if outcome == "ready":
                logger.info("Database readiness confirmed")
            else:
                logger.warning("Database readiness failed (%s)", outcome)
        self.outcome = outcome
        self.checked_at = monotonic()

    async def monitor(self, engine):
        while True:
            await self.check(engine)
            await asyncio.sleep(INTERVAL)


def diagnose(exc):
    original = exc.orig if isinstance(exc, DBAPIError) else None
    code = getattr(original, "sqlstate", "")
    if isinstance(original, DatabaseRoleError):
        return "runtime role bypasses row-level security"
    if code in {"42P01", "3F000"}:
        return "schema missing; apply Alembic migrations to the configured branch and database"
    if code == "42501":
        return "missing runtime grants; apply runtime.sql as the database owner"
    if code in {"28000", "28P01", "3D000"}:
        return "database name or credentials rejected; check the Neon runtime connection string"
    if isinstance(exc, TimeoutError) or code in {"57014", "55P03"}:
        return "database deadline exceeded"
    return "connection or query failed; check the Neon endpoint, credentials and TLS configuration"
