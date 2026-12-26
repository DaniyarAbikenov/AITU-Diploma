"""Ways of signing in beyond the password, and what proving an address does to an account that never proved it."""
from datetime import datetime, timezone

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.security import revoke_sessions
from app.models import PasskeyCredential, User, UserIdentity
from app.services import telegram_webapp as webapp


def take_back_unproved(db: Session, u: User) -> None:
    """The owner of the mailbox has just proved it. If the account on that address never proved it, whoever made the account
    may have typed someone else's address: their password, passkeys and sessions are voided and the address is marked proved.
    The new owner sets a password through «Забыли пароль?». The caller commits."""
    if u.email_verified_at is not None:
        return
    u.email_verified_at = datetime.now(timezone.utc)
    u.password_hash = webapp.unusable_password()
    db.execute(delete(PasskeyCredential).where(PasskeyCredential.user_id == u.id))
    revoke_sessions(db, u.id)


def of_user(db: Session, user_id: int) -> list[UserIdentity]:
    return list(db.scalars(select(UserIdentity).where(UserIdentity.user_id == user_id).order_by(UserIdentity.id)))
