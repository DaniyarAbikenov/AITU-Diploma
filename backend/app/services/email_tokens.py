"""One-time links from letters: «confirm the address» and «reset the password».

The token is 256 random bits, only its SHA-256 is stored and it works once. It is bound to the address it was sent to: if the
account's address changes meanwhile, the link is dead. Nothing here trusts an address typed by a person: an address counts
as proved only when its owner opened the link from a letter."""
import hashlib
import logging
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import ApiError
from app.models import EmailToken, User
from app.services import mail
from app.services import telegram_webapp as webapp

log = logging.getLogger("app.email_tokens")
TTL = {"confirm": timedelta(hours=24), "reset": timedelta(hours=1)}
PATH = {"confirm": "/confirm-email", "reset": "/reset-password"}
TEMPLATE = {"confirm": "confirm_email", "reset": "password_reset"}
DEAD = "Ссылка устарела или уже использована"


def _hash(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def can_mail(u: User) -> bool:
    """A real address that can get a letter: not the placeholder of a Telegram account."""
    return not webapp.has_placeholder(u.email)


def send(db: Session, u: User, purpose: str) -> bool:
    """Makes a link and queues the letter; the caller commits. False when nothing was sent: mail is off, the address is
    a placeholder or the site's address (APP_URL) is not set. Earlier unused links of the same kind are void."""
    if not can_mail(u) or not settings.app_url or not mail.enabled(db):
        return False
    raw = secrets.token_urlsafe(32)
    try:
        link = mail.safe_link(f"{settings.app_url}{PATH[purpose]}?token={raw}")
        letter = mail.enqueue(db, u.email, TEMPLATE[purpose], lang=u.language or "ru", user_id=u.id,
                              params={"name": u.name, "link": link, "hours": int(TTL[purpose].total_seconds() // 3600)})
    except mail.MailError as exc:  # nothing was added yet: the caller's work is intact
        log.warning("letter %s for #%s not queued: %s", purpose, u.id, exc)
        return False
    db.execute(delete(EmailToken).where(EmailToken.user_id == u.id, EmailToken.purpose == purpose))
    db.add(EmailToken(user_id=u.id, purpose=purpose, email=u.email, token_hash=_hash(raw), expires_at=_now() + TTL[purpose]))
    return letter.status != "skipped"


def spend(db: Session, raw: str, purpose: str) -> User:
    """The person behind a valid link; the link is used up. One answer for every kind of failure, so a link cannot be probed."""
    row = db.scalar(select(EmailToken).where(EmailToken.token_hash == _hash(raw), EmailToken.purpose == purpose).with_for_update())
    u = db.get(User, row.user_id) if row else None
    if row is None:
        raise ApiError(400, DEAD)
    exp = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=timezone.utc)
    if exp < _now() or u is None or not u.is_active or u.email != row.email:
        db.delete(row)
        db.commit()
        raise ApiError(400, DEAD)
    db.delete(row)
    return u
