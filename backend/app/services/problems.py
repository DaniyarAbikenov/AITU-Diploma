"""The context of a failed operation, kept for the administrator (models/support.ProblemCapture).

A failed statement import saves the uploaded file itself, encrypted (Fernet; the key is PROBLEMS_KEY, or derived from
JWT_SECRET), with the bank, the HTTP status, the reason and the request id that links it to the error log. Files are
kept `problems.keep_days` days (default 14) and at most MAX_FILES at a time; then only the row stays. A person who erases
their data takes their captures with them. Saving never raises: a failure here must not hide the original one."""
import base64
import hashlib
import logging
import os
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import SessionLocal
from app.core.errorlog import scrub
from app.models import ProblemCapture, User

log = logging.getLogger("app.problems")
MAX_FILE = 10 * 1024 * 1024
MAX_FILES = 200
KEEP_DAYS = 14


def _fernet():
    from cryptography.fernet import Fernet

    secret = os.getenv("PROBLEMS_KEY") or settings.jwt_secret
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(("problems|" + secret).encode()).digest()))


def seal(data: bytes) -> bytes:
    return _fernet().encrypt(data)


def unseal(blob: bytes) -> bytes:
    return _fernet().decrypt(blob)


def capture(user_id: int | None, kind: str, *, status: int | None, reason: str | None, bank: str | None = None,
            data: bytes | None = None, file_name: str | None = None, request_id: str | None = None,
            context: dict | None = None) -> int | None:
    """Own session, never raises. `reason` passes through `scrub`; the file is stored whole when it is within the limit."""
    try:
        with SessionLocal() as db:
            row = ProblemCapture(user_id=user_id, kind=kind, status=status, reason=scrub(reason or "", 500) or None,
                                 bank=(bank or "")[:40] or None, request_id=request_id, context=context)
            if data is not None:
                row.file_size = len(data)
                row.file_sha256 = hashlib.sha256(data).hexdigest()
                row.file_name = os.path.basename(file_name or "")[:120] or None
                if len(data) <= MAX_FILE:
                    row.blob = seal(data)
            db.add(row)
            db.commit()
            prune(db)
            return row.id
    except Exception:
        log.exception("could not save the context of a failed operation")
        return None


def keep_days(db: Session) -> int:
    from app.services import sysvars

    try:
        return max(1, min(365, int(sysvars.get(db, "problems.keep_days", KEEP_DAYS))))
    except (TypeError, ValueError):
        return KEEP_DAYS


def ensure_variables(db: Session) -> None:
    from app.services import sysvars

    if sysvars.get(db, "problems.keep_days") is None:
        sysvars.put(db, "problems.keep_days", KEEP_DAYS, None, category="threshold",
                    title_ru="Сколько дней хранить файлы неудачных загрузок выписок", unit="дн.")
        db.commit()


def prune(db: Session) -> int:
    """Files older than the limit, or beyond MAX_FILES, are dropped; the rows stay. Commits."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=keep_days(db))
    now = datetime.now(timezone.utc)
    n = db.execute(update(ProblemCapture).where(ProblemCapture.at < cutoff, ProblemCapture.blob.is_not(None))
                   .values(blob=None, purged_at=now)).rowcount or 0
    have = db.scalar(select(func.count(ProblemCapture.id)).where(ProblemCapture.blob.is_not(None))) or 0
    if have > MAX_FILES:
        edge = db.scalar(select(ProblemCapture.id).where(ProblemCapture.blob.is_not(None))
                         .order_by(ProblemCapture.id.desc()).offset(MAX_FILES).limit(1))
        if edge:
            n += db.execute(update(ProblemCapture).where(ProblemCapture.id <= edge, ProblemCapture.blob.is_not(None))
                            .values(blob=None, purged_at=now)).rowcount or 0
    db.commit()
    return n


def forget(db: Session, user: User) -> None:
    db.execute(delete(ProblemCapture).where(ProblemCapture.user_id == user.id))
