"""Registry of system variables: one place for the numbers that are not the user's (taxes, rates, liquidity of assets by
type, thresholds). The admin sets them; calculations read them with `get`. Nothing here has a built-in number: a
variable that was not set is None and the caller shows "not set" or uses its own marked temporary default."""
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.models import SystemVariable, SystemVariableVersion

CATEGORIES = ("tax", "rate", "liquidity", "threshold", "price", "other")


def get(db: Session, key: str, default=None):
    row = db.scalar(select(SystemVariable).where(SystemVariable.key == key))
    return default if row is None or row.value is None else row.value


def get_many(db: Session, prefix: str) -> dict:
    rows = db.scalars(select(SystemVariable).where(SystemVariable.key.like(prefix.replace("%", "") + "%"))).all()
    return {r.key: r.value for r in rows}


def put(db: Session, key: str, value, who_id: int | None, *, category: str | None = None, title_ru: str | None = None,
        unit: str | None = None, note: str | None = None) -> SystemVariable:
    """Creates the variable or writes a new version of it. Commits are the caller's."""
    now = datetime.now(timezone.utc)
    row = db.scalar(select(SystemVariable).where(SystemVariable.key == key))
    if row is None:
        row = SystemVariable(key=key, category=category or "other", title_ru=title_ru or key, unit=unit, value=value,
                             version=1, updated_at=now, updated_by=who_id)
        db.add(row)
        db.flush()
    else:
        row.version += 1
        row.value, row.updated_at, row.updated_by = value, now, who_id
        for attr, v in (("category", category), ("title_ru", title_ru), ("unit", unit)):
            if v is not None:
                setattr(row, attr, v)
    db.add(SystemVariableVersion(variable_id=row.id, version=row.version, value=value, note=note, changed_at=now,
                                 changed_by=who_id))
    return row


def check_key(key: str) -> str:
    key = key.strip()
    ok = 0 < len(key) <= 80 and all(c.islower() or c.isdigit() or c in "._-" for c in key) and key[0].isalpha()
    if not ok:
        raise ApiError(422, "Ключ: строчные латинские буквы, цифры, точка, дефис, подчёркивание; начинается с буквы")
    return key
