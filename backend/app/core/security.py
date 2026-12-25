import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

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


IMPERSONATION_TTL = timedelta(minutes=30)
SEEN_EVERY = timedelta(minutes=5)

# what an administrator working in someone's account cannot do: sign-in, consent, giving access, taking all the data
IMPERSONATION_NEVER = ("/api/v1/auth/password", "/api/v1/auth/sessions", "/api/v1/me/delete-account", "/api/v1/me/export", "/api/v1/me/import",
                       "/api/v1/me/consent", "/api/v1/admin", "/api/v1/who-is-boss", "/api/v1/push")


def _check_impersonation(request: Request, db: Session, row) -> None:
    from app.models import User

    admin = db.get(User, row.impersonator_id)
    if admin is None or not admin.is_active or admin.role != "admin":
        raise ApiError(401, "Вход от имени пользователя больше не действует")
    path, method = request.url.path, request.method
    read = method in ("GET", "HEAD", "OPTIONS")
    if (path.startswith(IMPERSONATION_NEVER) or (path == "/api/v1/me" and method == "DELETE")
            or (path.startswith("/api/v1/shares") and not read) or request.headers.get("x-view-as") is not None):
        raise ApiError(403, "Это действие недоступно при входе от имени пользователя")


def create_token(db: Session, user_id: int, device: str | None = None, impersonator_id: int | None = None) -> str:
    from app.models import AuthSession

    now = datetime.now(timezone.utc)
    exp = now + (IMPERSONATION_TTL if impersonator_id else SESSION_TTL)
    row = AuthSession(id=secrets.token_hex(16), user_id=user_id, created_at=now, expires_at=exp, device=device,
                      impersonator_id=impersonator_id)
    db.execute(delete(AuthSession).where(AuthSession.expires_at < now).execution_options(synchronize_session=False))
    db.add(row)
    db.commit()
    return _jwt(row.id, user_id, now, exp)


def _jwt(jti: str, user_id: int, now: datetime, exp: datetime) -> str:
    return jwt.encode({"sub": str(user_id), "jti": jti, "iat": now, "exp": exp}, settings.jwt_secret, algorithm="HS256")


# The sign-in lives in an httpOnly cookie: the page's scripts never see it, so a script injected into the page cannot
# carry it away. Bearer tokens are still accepted for the sessions signed in before the cookie (ADR-0005).
SESSION_TTL = timedelta(days=settings.session_days)
RENEW_AFTER = timedelta(days=1)  # the cookie is extended at most once a day, not on every request
SESSION_COOKIE = "__Host-session" if settings.production else "session"
BACK_COOKIE = "__Host-session-back" if settings.production else "session_back"  # the administrator's own sign-in
SAFE_METHODS = ("GET", "HEAD", "OPTIONS")


def _aware(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)  # SQLite returns naive datetimes


def cookie_header(name: str, value: str = "", max_age: int = 0) -> str:
    parts = [f"{name}={value}", "Path=/", f"Max-Age={max(0, max_age)}", "HttpOnly", "SameSite=Lax"]
    if settings.production:
        parts.append("Secure")
    return "; ".join(parts)


def queue_cookie(request: Request, name: str, value: str = "", max_age: int = 0) -> None:
    """Set-Cookie for this answer, whatever it is (an error too): written by core/middleware.GuardMiddleware."""
    cookies = getattr(request.state, "set_cookies", None) or []
    request.state.set_cookies = [*cookies, cookie_header(name, value, max_age)]


def csrf_for(session_id: str) -> str:
    """The token every changing request signed in by cookie must carry in X-CSRF-Token: another site can make the
    browser send the cookie, but cannot read this value."""
    return hmac.new(settings.jwt_secret.encode(), f"csrf:{session_id}".encode(), hashlib.sha256).hexdigest()


def check_origin(request: Request) -> None:
    """A changing request from a page of another site is refused (the browser always sends Origin with those)."""
    origin = request.headers.get("origin")
    if not origin:
        return
    host = request.headers.get("x-forwarded-host") if settings.trusted_proxy else None
    if origin in settings.cors_origins or urlsplit(origin).netloc == (host or request.headers.get("host")):
        return
    raise ApiError(403, "Запрос с чужого сайта отклонён")


def sign_in(request: Request, db: Session, user_id: int, device: str | None = None,
            impersonator_id: int | None = None) -> str:
    """A new session in the cookie. Returns the CSRF token of that session."""
    token = create_token(db, user_id, device, impersonator_id)
    ttl = IMPERSONATION_TTL if impersonator_id else SESSION_TTL
    queue_cookie(request, SESSION_COOKIE, token, int(ttl.total_seconds()))
    return csrf_for(jwt.decode(token, options={"verify_signature": False})["jti"])


def session_of(db: Session, token: str | None):
    """The live session row of a token, or None."""
    from app.models import AuthSession

    if not token:
        return None
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"],
                             options={"require": ["exp", "iat", "sub", "jti"]})
        row = db.get(AuthSession, str(payload["jti"]))
    except (jwt.PyJWTError, ValueError, KeyError):
        return None
    if row is None or str(row.user_id) != payload["sub"] or _aware(row.expires_at) <= datetime.now(timezone.utc):
        return None
    return row


def _renew(request: Request, db: Session, row) -> None:
    """While the person keeps using the app the sign-in keeps going: 30 days from the last day of use."""
    now = datetime.now(timezone.utc)
    if row.impersonator_id or _aware(row.expires_at) - now > SESSION_TTL - RENEW_AFTER:
        return
    row.expires_at = now + SESSION_TTL
    db.commit()
    queue_cookie(request, SESSION_COOKIE, _jwt(row.id, row.user_id, now, row.expires_at), int(SESSION_TTL.total_seconds()))


def revoke_sessions(db: Session, user_id: int, only: str | None = None) -> None:
    from app.models import AuthSession

    stmt = delete(AuthSession).where(AuthSession.user_id == user_id)
    db.execute(stmt.where(AuthSession.id == only) if only else stmt)


def current_session(request: Request, authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    from app.models import User

    by_cookie = not authorization
    if authorization and not authorization.lower().startswith("bearer "):
        raise ApiError(401, "Требуется авторизация")
    token = authorization[7:] if authorization else request.cookies.get(SESSION_COOKIE)
    if not token:
        raise ApiError(401, "Требуется авторизация")
    row = session_of(db, token)
    if row is None:
        if by_cookie:
            queue_cookie(request, SESSION_COOKIE)
        raise ApiError(401, "Недействительный или просроченный токен")
    if by_cookie and request.method not in SAFE_METHODS:
        check_origin(request)
        if not hmac.compare_digest(request.headers.get("x-csrf-token", ""), csrf_for(row.id)):
            raise ApiError(403, "Страница устарела: обновите её и повторите", code="csrf")
    request.state.session_token = token
    if row.impersonator_id:
        _check_impersonation(request, db, row)
    user = db.get(User, row.user_id)
    if user is not None:
        request.state.actor = {"id": user.id, "role": user.role, "imp": row.impersonator_id}
        now = datetime.now(timezone.utc)
        seen = user.last_seen_at and user.last_seen_at.replace(tzinfo=user.last_seen_at.tzinfo or timezone.utc)
        if not row.impersonator_id and (seen is None or now - seen > SEEN_EVERY):
            user.last_seen_at = now
            db.commit()
    if by_cookie:
        _renew(request, db, row)
    return row


# observers and operators read only: these are the only writes they may make (their own sign-in)
OWN_SESSION_WRITES = ("/api/v1/auth/logout", "/api/v1/auth/password", "/api/v1/auth/sessions", "/api/v1/auth/sessions/others")


# works for everybody while the site is under maintenance: signing in and out, and asking what is open
OPEN_IN_MAINTENANCE = ("/api/v1/auth/", "/api/v1/features")


def principal(request: Request, session=Depends(current_session), db: Session = Depends(get_db)):
    """Who signed in (never the person whose data is being read)."""
    from app.models import User

    user = db.get(User, session.user_id)
    if user is None or not user.is_active or demo_account_off(user.email):
        raise ApiError(401, "Пользователь не найден")
    request.state.principal = user
    if user.role != "admin" and not session.impersonator_id and not request.url.path.startswith(OPEN_IN_MAINTENANCE):
        from app.services import features

        if words := features.public(db)["maintenance"]:
            raise ApiError(503, words, code="maintenance")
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
