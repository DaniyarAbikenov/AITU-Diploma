"""Codes sent to an address to prove it where a link is awkward (inside the Telegram Mini App). Six digits, ten minutes,
five tries, one live code per asker. Whoever types the address is not trusted: only the code that came to it counts."""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import ApiError
from app.models import EmailCode
from app.services import mail

TTL = timedelta(minutes=10)
TRIES = 5
BAD = "Код неверный или устарел"


def _hash(key: str, code: str) -> str:
    return hmac.new(settings.jwt_secret.encode(), f"{key}|{code}".encode(), hashlib.sha256).hexdigest()


def send(db: Session, key: str, email: str, lang: str = "ru") -> None:
    """Makes a code and queues the letter; the caller commits. 409 when letters cannot be sent at all."""
    if not mail.enabled(db):
        raise ApiError(409, "Отправка писем сейчас выключена. Войдите по паролю или попробуйте позже.")
    code = f"{secrets.randbelow(10**6):06d}"
    letter = mail.enqueue(db, email, "login_code", lang=lang, params={"code": code})
    db.execute(delete(EmailCode).where(EmailCode.key == key))
    db.add(EmailCode(key=key, email=email, code_hash=_hash(key, code), expires_at=datetime.now(timezone.utc) + TTL))
    if letter.status == "skipped":
        raise ApiError(409, "Отправка писем сейчас выключена. Войдите по паролю или попробуйте позже.")


def check(db: Session, key: str, email: str, code: str) -> None:
    """Passes only for the live code of this asker for this very address; spends it. Commits a wrong try."""
    row = db.scalar(select(EmailCode).where(EmailCode.key == key).with_for_update())
    if row is None:
        raise ApiError(400, BAD)
    exp = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=timezone.utc)
    if exp < datetime.now(timezone.utc) or row.attempts >= TRIES:
        db.delete(row)
        db.commit()
        raise ApiError(400, BAD)
    if row.email != email or not hmac.compare_digest(row.code_hash, _hash(key, code.strip())):
        row.attempts += 1
        db.commit()
        raise ApiError(400, BAD)
    db.delete(row)
