import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, Header, Request
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.config import demo_account_off, settings
from app.core.db import get_db
from app.core.errors import ApiError


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"{salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        salt_hex, digest_hex = stored.split("$")
        digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex), n=2**14, r=8, p=1)
    except ValueError:
        return False
    return hmac.compare_digest(digest.hex(), digest_hex)


DUMMY_HASH = hash_password("not a real password")  # verified for an unknown address, so the time is the same


def device_label(request: Request | None) -> str | None:
    """A short "Browser · system" label from the User-Agent, for the list of sessions; never the raw header."""
    ua = (request.headers.get("user-agent") if request else None) or ""
    if not ua:
        return None
    browser = next((n for k, n in (("Edg/", "Edge"), ("OPR/", "Opera"), ("Firefox/", "Firefox"), ("Chrome/", "Chrome"),
                                   ("Safari/", "Safari")) if k in ua), "Браузер")
    system = next((n for k, n in (("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android"), ("Windows", "Windows"),
                                  ("Mac OS X", "macOS"), ("Linux", "Linux")) if k in ua), None)
    return f"{browser} · {system}" if system else browser


def create_token(db: Session, user_id: int, device: str | None = None) -> str:
    from app.models import AuthSession

    now = datetime.now(timezone.utc)
    exp = now + timedelta(hours=settings.jwt_ttl_hours)
    row = AuthSession(id=secrets.token_hex(16), user_id=user_id, created_at=now, expires_at=exp, device=device)
    db.execute(delete(AuthSession).where(AuthSession.expires_at < now))
    db.add(row)
    db.commit()
    return jwt.encode({"sub": str(user_id), "jti": row.id, "iat": now, "exp": exp}, settings.jwt_secret, algorithm="HS256")


def revoke_sessions(db: Session, user_id: int, only: str | None = None) -> None:
    from app.models import AuthSession

    stmt = delete(AuthSession).where(AuthSession.user_id == user_id)
    db.execute(stmt.where(AuthSession.id == only) if only else stmt)


def current_session(authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    from app.models import AuthSession

    if not authorization or not authorization.lower().startswith("bearer "):
        raise ApiError(401, "Требуется авторизация")
    try:
        payload = jwt.decode(authorization[7:], settings.jwt_secret, algorithms=["HS256"],
                             options={"require": ["exp", "iat", "sub", "jti"]})
        row = db.get(AuthSession, str(payload["jti"]))
        ok = row is not None and str(row.user_id) == payload["sub"]
    except (jwt.PyJWTError, ValueError, KeyError):
        ok = False
    if not ok:
        raise ApiError(401, "Недействительный или просроченный токен")
    return row


# observers and operators read only: these are the only writes they may make (their own sign-in)
OWN_SESSION_WRITES = ("/api/v1/auth/logout", "/api/v1/auth/password", "/api/v1/auth/sessions", "/api/v1/auth/sessions/others")


def principal(request: Request, session=Depends(current_session), db: Session = Depends(get_db)):
    """Who signed in (never the person whose data is being read)."""
    from app.models import User

    user = db.get(User, session.user_id)
    if user is None or not user.is_active or demo_account_off(user.email):
        raise ApiError(401, "Пользователь не найден")
    request.state.principal = user
    return user


def current_user(request: Request, who=Depends(principal), x_view_as: str | None = Header(default=None),
                 db: Session = Depends(get_db)):
    """The person whose data the request is about.

    user, admin: themselves. operator: themselves for reading; with X-View-As: <user id> an operator or admin reads
    another person's data, GET only, and every such read is written to the audit log. Writes by an operator are
    refused here, for the whole API. observer: no own data; the shared accounts are under /shared."""
    from app.core.roles import ADMIN, OBSERVER, OPERATOR, audit
    from app.models import User

    write = request.method not in ("GET", "HEAD", "OPTIONS")
    if who.role == OBSERVER:
        if request.url.path not in OWN_SESSION_WRITES and not (request.url.path == "/api/v1/me" and not write):
            raise ApiError(403, "Наблюдатель видит только счета, к которым ему дали доступ")
    if who.role == OPERATOR and write and request.url.path not in OWN_SESSION_WRITES:
        raise ApiError(403, "Оператор только читает данные")
    if x_view_as is None:
        return who
    if who.role not in (OPERATOR, ADMIN):
        raise ApiError(403, "Недостаточно прав")
    if write:
        raise ApiError(403, "Чужие данные можно только читать")
    if not x_view_as.isdigit():
        raise ApiError(422, "X-View-As: нужен номер пользователя")
    target = db.get(User, int(x_view_as))
    if target is None or demo_account_off(target.email):
        raise ApiError(404, "Пользователь не найден")
    if target.id != who.id:
        audit(db, who, "view_user_data", target.id, f"GET {request.url.path}")
        db.commit()
    return target
