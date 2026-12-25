"""Additive schema upgrade for databases created before a column or an index existed.

There is no Alembic yet (docs/decisions.md): `create_all` creates missing tables but never alters existing ones.
This adds missing nullable or server-defaulted columns and plain indexes so an existing database (with real user data) keeps
working after an upgrade. It never drops, renames or rewrites anything."""
import logging

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

from app.core.db import Base

log = logging.getLogger(__name__)


def prepare_schema(engine: Engine) -> None:
    """Brings any database, new or old, to the shape of the models. Safe to run at every start."""
    Base.metadata.create_all(engine)
    add_missing_columns(engine)
    add_missing_indexes(engine)


def add_missing_indexes(engine: Engine) -> list[str]:
    """Indexes the models have and an existing table does not. Unique ones are only reported: on real data they may meet
    duplicates, and then the start would fail. Returns the names created."""
    insp = inspect(engine)
    created: list[str] = []
    for table in Base.metadata.sorted_tables:
        if not insp.has_table(table.name):
            continue
        have = {i["name"] for i in insp.get_indexes(table.name)}
        for index in sorted(table.indexes, key=lambda i: i.name):
            if index.name in have:
                continue
            if index.unique:
                log.warning("Unique index %s is missing: create it by hand", index.name)
                continue
            index.create(engine, checkfirst=True)
            created.append(index.name)
    if created:
        log.info("Created indexes: %s", ", ".join(created))
    return created


def add_missing_columns(engine: Engine) -> list[str]:
    insp = inspect(engine)
    added: list[str] = []
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if not insp.has_table(table.name):
                continue
            have = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name in have:
                    continue
                if not col.nullable and col.server_default is None:
                    raise RuntimeError(f"{table.name}.{col.name}: a new NOT NULL column needs a server default")
                ddl = f"ALTER TABLE {table.name} ADD COLUMN {col.name} {col.type.compile(engine.dialect)}"
                if col.server_default is not None:
                    default = col.server_default.arg
                    default = default if isinstance(default, str) else str(default.compile(dialect=engine.dialect))
                    if isinstance(col.server_default.arg, str):
                        default = "'" + default.replace("'", "''") + "'"
                    ddl += f" DEFAULT {default}"
                    if not col.nullable:
                        ddl += " NOT NULL"
                conn.execute(text(ddl))
                added.append(f"{table.name}.{col.name}")
    if added:
        log.info("Added columns: %s", ", ".join(added))
    relax_not_null(engine)
    retire_for_goals(engine)
    return added


def retire_for_goals(engine: Engine) -> int:
    """The flag «для целей» (accounts.for_goals) is gone: what a deposit is for is now said by the type «накопительный»
    and by a goal linked to the account. Turns the old marks into that once, so no marked account becomes spendable:
    a deposit already linked to a goal stays a deposit (the link keeps it out of the daily limit); any other marked
    account becomes «накопительный» and its top-ups stop counting as spending (the flag overrode that rule).
    The column itself stays (nothing is dropped), cleared, so a second run changes nothing. Returns the accounts changed."""
    insp = inspect(engine)
    if not insp.has_table("accounts") or "for_goals" not in {c["name"] for c in insp.get_columns("accounts")}:
        return 0
    linked = ("(SELECT account_id FROM goals WHERE account_id IS NOT NULL)" if insp.has_table("goals")
              else "(SELECT NULL WHERE 1 = 0)")
    with engine.begin() as conn:
        n = conn.execute(text("SELECT COUNT(*) FROM accounts WHERE for_goals = :yes"), {"yes": True}).scalar() or 0
        if not n:
            return 0
        conn.execute(text(f"UPDATE accounts SET kind = 'savings', count_topups = :no WHERE for_goals = :yes "
                          f"AND NOT (COALESCE(kind, '') = 'deposit' AND id IN {linked})"), {"yes": True, "no": False})
        conn.execute(text("UPDATE accounts SET for_goals = :no WHERE for_goals = :yes"), {"yes": True, "no": False})
    log.info("Retired the «для целей» mark on %d accounts", n)
    return n


def resync_savings_topups(db) -> int:
    """Top-ups of «накопительный» accounts became spending for every such account (services/savings). The flag is derived,
    so past months only need one rebuild: once, for the users who have such an account; a mark in the system variables
    keeps later starts from repeating it. Returns the users rebuilt."""
    from sqlalchemy import select

    from app.models import Account, User
    from app.services import matching, sysvars

    key = "migration.savings_topups"
    if sysvars.get(db, key) is not None:
        return 0
    ids = list(db.scalars(select(Account.user_id).where(Account.kind == "savings").distinct()))
    for user in db.scalars(select(User).where(User.id.in_(ids))).all():
        matching.sync(db, user)  # the top-ups first, then the links and the goals that read them
    sysvars.put(db, key, True, None, title_ru="Пополнения накопительных счетов пересчитаны")
    db.commit()
    if ids:
        log.info("Rebuilt savings top-ups for %d users", len(ids))
    return len(ids)


# Columns that used to be NOT NULL and are now optional (the model says nullable, an old database still says NOT NULL).
# Making a column optional only widens what the table accepts, so older code keeps working (expand step).
RELAXED = (("transactions", "account_id"),)


def relax_not_null(engine: Engine) -> list[str]:
    insp = inspect(engine)
    done: list[str] = []
    for table, column in RELAXED:
        if not insp.has_table(table):
            continue
        col = next((c for c in insp.get_columns(table) if c["name"] == column), None)
        if col is None or col["nullable"]:
            continue
        if engine.dialect.name == "sqlite":
            _rebuild_sqlite(engine, table)
        else:
            with engine.begin() as conn:
                conn.execute(text(f"ALTER TABLE {table} ALTER COLUMN {column} DROP NOT NULL"))
        done.append(f"{table}.{column}")
    if done:
        log.info("Made optional: %s", ", ".join(done))
    return done


def _rebuild_sqlite(engine: Engine, table: str) -> None:
    """SQLite cannot drop NOT NULL in place: copy the rows aside, recreate the table from the model, copy back.
    All in one transaction, so a failure leaves the old table untouched."""
    meta = Base.metadata.tables[table]
    have = {c["name"] for c in inspect(engine).get_columns(table)}
    cols = ", ".join(c.name for c in meta.columns if c.name in have)
    with engine.begin() as conn:
        conn.execute(text(f"DROP TABLE IF EXISTS {table}_old"))
        conn.execute(text(f"CREATE TABLE {table}_old AS SELECT {cols} FROM {table}"))
        conn.execute(text(f"DROP TABLE {table}"))
        meta.create(conn)
        conn.execute(text(f"INSERT INTO {table} ({cols}) SELECT {cols} FROM {table}_old"))
        conn.execute(text(f"DROP TABLE {table}_old"))


def drop_progress(engine: Engine) -> list[str]:
    """Undo of the «Мой путь» change: the awards table and the hidden-companion column (used by tests and by hand;
    the app itself never drops anything). `create_all` + `add_missing_columns` bring both back."""
    insp = inspect(engine)
    done: list[str] = []
    with engine.begin() as conn:
        if insp.has_table("progress_awards"):
            conn.execute(text("DROP TABLE progress_awards"))
            done.append("progress_awards")
        if insp.has_table("users") and any(c["name"] == "companion_hidden" for c in insp.get_columns("users")):
            conn.execute(text("ALTER TABLE users DROP COLUMN companion_hidden"))
            done.append("users.companion_hidden")
    return done


def switch_off_category_votes(db) -> int:
    """Sharing category choices became opt-in (2026-12-25): once, everybody who had it on by default is switched off and
    their votes leave the shared registry. A mark in the system variables keeps later starts from repeating it, so a
    person who switches it on again stays on. Returns the users switched off."""
    from sqlalchemy import select

    from app.models import User
    from app.services import merchant_hints, sysvars

    key = "migration.category_votes_off"
    if sysvars.get(db, key) is not None:
        return 0
    users = db.scalars(select(User).where(User.share_category_votes.is_(True))).all()
    for u in users:
        u.share_category_votes = False
        merchant_hints.forget(db, u)
    sysvars.put(db, key, True, None, title_ru="Подсказки категорий выключены у всех (стали по согласию)")
    db.commit()
    if users:
        log.info("Switched off category sharing for %d users", len(users))
    return len(users)
