"""Ways of signing in beyond the password, and what proving an address does to an account that never proved it."""
from datetime import datetime, timezone

from sqlalchemy import delete, or_, select, update
from sqlalchemy.orm import Session

from app.core.security import revoke_sessions
from app.models import (
    McpToken,
    OauthCode,
    OAuthState,
    PasskeyChallenge,
    PasskeyCredential,
    TelegramCode,
    TelegramLink,
    TelegramPending,
    User,
    UserIdentity,
)
from app.services import telegram_webapp as webapp


def close_other_doors(db: Session, u: User, keep_telegram: bool = False) -> None:
    """A new password means the account answers to it alone: sessions, passkeys, MCP tokens, the Telegram chat and outside
    sign-ins end, together with the links and codes that are still on their way to becoming one. Kept: an outside sign-in
    with the account's own address (it proves the same mailbox a reset does) and Telegram where it is the person's own
    door: an account made in Telegram, or the change made from there (`keep_telegram`). The caller commits."""
    revoke_sessions(db, u.id)
    for model in (PasskeyCredential, PasskeyChallenge, OauthCode, TelegramCode):
        db.execute(delete(model).where(model.user_id == u.id))
    db.execute(delete(OAuthState).where(OAuthState.link_user_id == u.id))
    db.execute(delete(UserIdentity).where(UserIdentity.user_id == u.id, or_(UserIdentity.email.is_(None), UserIdentity.email != u.email)))
    db.execute(update(McpToken).where(McpToken.user_id == u.id, McpToken.revoked_at.is_(None)).values(revoked_at=datetime.now(timezone.utc)))
    if not keep_telegram and not webapp.has_placeholder(u.email):
        db.execute(delete(TelegramPending).where(TelegramPending.user_id == u.id))
        db.execute(delete(TelegramLink).where(TelegramLink.user_id == u.id))


def take_back_unproved(db: Session, u: User) -> None:
    """The owner of the mailbox has just proved it. If the account on that address never proved it, whoever made the account
    may have typed someone else's address: their password and every other way in are voided and the address is marked proved.
    The new owner sets a password through «Забыли пароль?». The caller commits."""
    if u.email_verified_at is not None:
        return
    u.email_verified_at = datetime.now(timezone.utc)
    u.password_hash = webapp.unusable_password()
    close_other_doors(db, u)


def of_user(db: Session, user_id: int) -> list[UserIdentity]:
    return list(db.scalars(select(UserIdentity).where(UserIdentity.user_id == user_id).order_by(UserIdentity.id)))
