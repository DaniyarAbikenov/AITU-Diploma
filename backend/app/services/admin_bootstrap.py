"""The first administrator. Nobody can sign up as one (see core/roles.SELF_REGISTER), so the first one comes from outside:

- `python -m app.make_admin <email>` run by a person with access to the server (app/make_admin.py);
- ADMIN_BOOTSTRAP_EMAIL + ADMIN_BOOTSTRAP_PASSWORD in the environment, read once at startup (bootstrap_from_env).

Both go through ensure_admin. The password is never logged."""
import logging
import os

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import passwords
from app.core.roles import ADMIN
from app.core.security import hash_password, revoke_sessions
from app.models import AuditLog, User

log = logging.getLogger(__name__)


class AdminSetupError(ValueError):
    """The text is shown to the person who runs the command; it never contains the password."""


def ensure_admin(db: Session, email: str, password: str | None, name: str = "Администратор",
                 must_change_password: bool = False) -> str:
    """Promotes the existing user (password and data untouched) or creates the administrator. Returns "created" or
    "promoted"; nothing is written when the user is already an active administrator ("unchanged")."""
    email = email.strip().lower()
    if "@" not in email or len(email) > 255:
        raise AdminSetupError("Нужен адрес электронной почты")
    u = db.scalar(select(User).where(User.email == email))
    if u is None:
        if not password:
            raise AdminSetupError("Для нового пользователя нужен пароль")
        if why := passwords.problem_with(password, email):
            raise AdminSetupError(why)
        db.add(User(email=email, name=name, password_hash=hash_password(password), role=ADMIN,
                    must_change_password=must_change_password))
        db.commit()
        return "created"
    if u.role == ADMIN and u.is_active:
        return "unchanged"
    db.add(AuditLog(actor_id=None, actor_role="system", action="make_admin", subject_id=u.id, detail=f"{u.role} -> admin"))
    u.role, u.is_active = ADMIN, True
    revoke_sessions(db, u.id)  # the new role applies at the next sign-in
    db.commit()
    return "promoted"


def bootstrap_from_env(db: Session) -> str | None:
    """At startup: when ADMIN_BOOTSTRAP_EMAIL and ADMIN_BOOTSTRAP_PASSWORD are set and the system has no administrator
    at all, creates one who must change the password after the first sign-in. With an administrator present, or with
    the variables missing, does nothing, so it is safe to leave them set (remove the password after the first start)."""
    email, password = os.getenv("ADMIN_BOOTSTRAP_EMAIL", "").strip(), os.getenv("ADMIN_BOOTSTRAP_PASSWORD", "")
    if not email and not password:
        return None
    if not (email and password):
        log.warning("Administrator bootstrap skipped: both ADMIN_BOOTSTRAP_EMAIL and ADMIN_BOOTSTRAP_PASSWORD are needed")
        return None
    if db.scalar(select(User.id).where(User.role == ADMIN).limit(1)) is not None:
        return None
    try:
        # an existing account with this address is promoted and keeps its own password
        existing = db.scalar(select(User.id).where(User.email == email.lower()))
        result = ensure_admin(db, email, password, must_change_password=existing is None)
    except AdminSetupError as e:
        log.error("Administrator bootstrap skipped: %s", e)
        return None
    log.info("Administrator %s: %s (change the password after the first sign-in, then remove ADMIN_BOOTSTRAP_PASSWORD)",
             result, email.lower())
    return result
