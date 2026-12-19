"""Several web workers share one database (WEB_CONCURRENCY): startup work is done by one at a time, and the periodic
jobs (rates, prices, reminders, mail) run in exactly one worker. Both rest on PostgreSQL advisory locks, which the
database drops by itself when a connection dies. SQLite (local run, tests) has one process: everything is allowed."""
from contextlib import contextmanager

from sqlalchemy import text

from app.core.db import engine

STARTUP_LOCK = 4_700_001
LEADER_LOCK = 4_700_002
_leader_conn = None


def _postgres() -> bool:
    return engine.dialect.name == "postgresql"


@contextmanager
def startup_lock():
    """Migrations, back-fills and reference data are idempotent but must not run at the same time in two workers."""
    if not _postgres():
        yield
        return
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.execute(text("SELECT pg_advisory_lock(:k)"), {"k": STARTUP_LOCK})
        try:
            yield
        finally:
            conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": STARTUP_LOCK})


def become_leader() -> bool:
    """True in the one worker that holds the lock for the life of the process (the connection stays open)."""
    global _leader_conn
    if not _postgres():
        return True
    if _leader_conn is not None:
        return True
    conn = engine.connect().execution_options(isolation_level="AUTOCOMMIT")
    if conn.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": LEADER_LOCK}).scalar():
        _leader_conn = conn
        return True
    conn.close()
    return False


def resign() -> None:
    global _leader_conn
    if _leader_conn is not None:
        _leader_conn.close()
        _leader_conn = None
