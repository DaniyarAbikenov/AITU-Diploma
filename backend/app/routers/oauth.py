"""Sign-in with Google (services/oauth.py). Everything answers 404 until GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET and APP_URL are set.

An address typed by a person is never a proof; only the provider's «email verified» is. With an account on that address the
provider's identity is connected to it (an account that never proved its address is taken back by the real owner of the
mailbox, see services/identities.py); with none, a new account is made after the same consent as on the site."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import came_from, logs
from app.core.config import CONSENT_VERSION, DEMO_EMAIL, demo_account_off, settings
from app.core.db import get_db
from app.core.errors import ApiError
from app.core.ratelimit import client_ip, hit
from app.core.security import check_origin, current_user, device_label, queue_cookie, sign_in
from app.models import PasskeyCredential, TelegramLink, User, UserIdentity
from app.schemas import AuthOut, InModel, Ok
from app.services import features, identities, oauth, profile
from app.services import telegram_webapp as webapp

router = APIRouter(tags=["oauth"])
COOKIE = "oauth_state"
PROFILE = "/navigator?tab=profile&section=security"


class StartOut(BaseModel):
    url: str


class IdentityOut(BaseModel):
    provider: str
    title: str
    email: str | None = None
    createdAt: str


class IdentitiesOut(BaseModel):
    available: list[str]
    items: list[IdentityOut]


class CompleteIn(InModel):
    ticket: str = Field(min_length=20, max_length=100)
    consent: bool = False
    cameFrom: str | None = Field(default=None, max_length=200)


def _go(request: Request, path: str) -> RedirectResponse:
    queue_cookie(request, COOKIE)  # the trip is over, the cookie goes
    return RedirectResponse(path, status_code=303)


def _failed(request: Request, why: str, back: str = "/login") -> RedirectResponse:
    return _go(request, f"{back}{'&' if '?' in back else '?'}oauth={why}")


@router.get("/auth/oauth/{key}/start")
def start(key: str, request: Request, db: Session = Depends(get_db)):
    p = oauth.provider(key)
    hit(db, [(20, ("oauth-start-ip", client_ip(request)))])
    url, state = oauth.begin(db, p)
    db.commit()
    queue_cookie(request, COOKIE, state, int(oauth.TTL.total_seconds()))
    return RedirectResponse(url, status_code=303)


@router.post("/me/identities/{key}/start", response_model=StartOut)
def start_link(key: str, request: Request, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """A signed-in person connects the provider to the account they are in."""
    check_origin(request)
    p = oauth.provider(key)
    hit(db, [(10, ("oauth-link", str(u.id)))])
    url, state = oauth.begin(db, p, link_user_id=u.id)
    db.commit()
    queue_cookie(request, COOKIE, state, int(oauth.TTL.total_seconds()))
    return StartOut(url=url)


def _usable(u: User | None) -> bool:
    return u is not None and u.is_active and u.email != DEMO_EMAIL and not demo_account_off(u.email)


@router.get("/auth/oauth/{key}/callback")
def callback(key: str, request: Request, code: str = "", state: str = "", error: str = "", db: Session = Depends(get_db)):
    p = oauth.provider(key)
    hit(db, [(30, ("oauth-callback-ip", client_ip(request)))])
    if error or not code:
        return _failed(request, "denied")
    try:
        row = oauth.take_state(db, p, state, request.cookies.get(COOKIE))
        c = oauth.fetch_claims(p, code, row)
    except ApiError as exc:
        return _failed(request, "unverified" if exc.code == "unverified" else "failed")
    now = datetime.now(timezone.utc)
    ident = db.scalar(select(UserIdentity).where(UserIdentity.provider == p.key, UserIdentity.subject == c.subject))

    if row.link_user_id is not None:  # a signed-in person connects this provider
        u = db.get(User, row.link_user_id)
        if not _usable(u):
            return _failed(request, "failed", PROFILE)
        if ident is not None and ident.user_id != u.id:
            db.commit()
            return _failed(request, "taken", PROFILE)
        if ident is None:
            if db.scalar(select(UserIdentity.id).where(UserIdentity.user_id == u.id, UserIdentity.provider == p.key)):
                db.commit()
                return _failed(request, "already", PROFILE)
            db.add(UserIdentity(user_id=u.id, provider=p.key, subject=c.subject, email=c.email))
        if c.email == u.email and u.email_verified_at is None:  # the provider proves this very address to the person in the session
            u.email_verified_at = now
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            return _failed(request, "taken", PROFILE)
        return _go(request, PROFILE)

    u = db.get(User, ident.user_id) if ident else db.scalar(select(User).where(User.email == c.email))
    if u is not None:
        if not _usable(u):
            db.commit()
            return _failed(request, "failed")
        if ident is None:
            identities.take_back_unproved(db, u)  # a no-op for an account whose address was proved
            db.add(UserIdentity(user_id=u.id, provider=p.key, subject=c.subject, email=c.email))
        else:
            ident.last_used_at = now
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            return _failed(request, "failed")
        request.state.actor = {"id": u.id, "role": u.role}
        logs.event("login", actor_role=u.role, via=p.key)
        sign_in(request, db, u.id, f"{p.title} · {device_label(request)}")
        return _go(request, "/navigator")

    try:
        features.check_registration(db)
    except ApiError:
        db.commit()
        return _failed(request, "closed")
    ticket = oauth.new_ticket(db, p, c)
    db.commit()
    return _go(request, f"/oauth-consent?ticket={ticket}")


@router.post("/auth/oauth/complete", response_model=AuthOut, status_code=201)
def complete(body: CompleteIn, request: Request, db: Session = Depends(get_db)):
    """A person the provider vouches for gives the consent and gets an account."""
    check_origin(request)
    hit(db, [(10, ("oauth-complete-ip", client_ip(request)))])
    if settings.require_consent and not body.consent:
        raise ApiError(422, "Нужно согласие на обработку персональных данных")
    features.check_registration(db)
    row = oauth.take_ticket(db, body.ticket)
    now = datetime.now(timezone.utc)
    if db.scalar(select(User.id).where(User.email == row.email)):
        db.rollback()
        raise ApiError(409, "Аккаунт с этой почтой уже есть. Войдите через Google ещё раз.")
    u = User(email=row.email, name=(row.name or row.email.split("@")[0])[:120], password_hash=webapp.unusable_password(), role="user",
             email_verified_at=now, consent_at=now if body.consent else None, consent_version=CONSENT_VERSION if body.consent else None,
             came_from=came_from.clean(body.cameFrom))
    try:
        db.add(u)
        db.flush()
        db.add(UserIdentity(user_id=u.id, provider=row.provider, subject=row.subject, email=row.email))
        db.delete(row)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ApiError(409, "Не удалось создать аккаунт. Войдите через Google ещё раз.") from None
    request.state.actor = {"id": u.id, "role": u.role}
    return AuthOut(csrf=sign_in(request, db, u.id, f"{oauth.PROVIDERS[row.provider].title} · {device_label(request)}"),
                   user=profile.user_out(db, u), onboarded=False)


@router.get("/me/identities", response_model=IdentitiesOut)
def my_identities(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return IdentitiesOut(available=oauth.available(), items=[
        IdentityOut(provider=i.provider, title=oauth.PROVIDERS[i.provider].title if i.provider in oauth.PROVIDERS else i.provider,
                    email=i.email, createdAt=i.created_at.isoformat()) for i in identities.of_user(db, u.id)])


@router.delete("/me/identities/{key}", response_model=Ok)
def disconnect(key: str, request: Request, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Not the last way in: another identity, Telegram, a passkey or a proved address (the password can be reset) must remain."""
    check_origin(request)
    mine = identities.of_user(db, u.id)
    found = next((i for i in mine if i.provider == key), None)
    if found is None:
        raise ApiError(404, "Не найдено")
    other_way = (len(mine) > 1 or u.email_verified_at is not None
                 or db.scalar(select(TelegramLink.id).where(TelegramLink.user_id == u.id)) is not None
                 or db.scalar(select(PasskeyCredential.id).where(PasskeyCredential.user_id == u.id)) is not None)
    if not other_way:
        raise ApiError(409, "Это единственный способ войти. Сначала подтвердите почту или подключите другой.")
    db.delete(found)
    db.commit()
    return Ok()
