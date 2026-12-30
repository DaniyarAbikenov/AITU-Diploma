"""Sign-in of the Telegram Mini App. Everything answers 404 until TELEGRAM_MINIAPP_ENABLED and the bot are set.
The session is a Bearer token kept in the page's memory (a cookie does not travel inside Telegram Web's frame)."""
from datetime import datetime, timezone
from typing import Literal

import jwt
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import came_from, lang, logs
from app.core.config import CONSENT_VERSION, DEMO_EMAIL, demo_account_off, settings
from app.core.db import get_db
from app.core.errors import ApiError
from app.core.ratelimit import clear, client_ip, hit
from app.core.security import DUMMY_HASH, create_token, csrf_for, verify_password
from app.models import AuthSession, TelegramLink, TelegramPending, User
from app.schemas import AuthOut, InModel, Ok
from app.services import email_codes, identities, profile
from app.services import telegram_webapp as webapp
from app.services.telegram_api import configured

router = APIRouter(tags=["telegram"])


class InitIn(InModel):
    initData: str = Field(max_length=4096)


class RegisterTgIn(InitIn):
    consent: bool = False
    name: str | None = Field(default=None, max_length=120)
    cameFrom: str | None = Field(default=None, max_length=200)


class LinkTgIn(InitIn):
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)


class EmailAskTg(InitIn):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=254)


class EmailVerifyTg(EmailAskTg):
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")
    consent: bool = False
    name: str | None = Field(default=None, max_length=120)
    cameFrom: str | None = Field(default=None, max_length=200)


class TelegramAuthOut(BaseModel):
    status: Literal["signed_in", "new"]  # new: no account for this Telegram user yet: register or sign in to an existing one
    firstName: str | None = None
    auth: AuthOut | None = None


def _open() -> None:
    if not (settings.telegram_miniapp_enabled and configured()):
        raise ApiError(404, "Не найдено")


def _verified(body: InitIn, request: Request, db: Session) -> dict:
    hit(db, [(30, ("tg-auth-ip", client_ip(request)))])
    try:
        return webapp.verify(body.initData)
    except webapp.BadInitData:
        raise ApiError(401, "Откройте Baiyz из Telegram ещё раз") from None


def _session(request: Request, db: Session, u: User) -> AuthOut:
    # a Bearer session: no cookie, so no CSRF check is needed for it (core/security.current_session)
    # every open of the Mini App signs in again (Telegram keeps nothing between opens): the earlier Telegram sessions of the
    # person go, so the list of sessions shows one «Telegram», not a row per open
    db.execute(delete(AuthSession).where(AuthSession.user_id == u.id, AuthSession.device == "Telegram")
               .execution_options(synchronize_session=False))
    token = create_token(db, u.id, "Telegram")
    request.state.actor = {"id": u.id, "role": u.role}
    logs.user_id.set(u.id)
    jti = jwt.decode(token, options={"verify_signature": False})["jti"]
    return AuthOut(token=token, csrf=csrf_for(jti), user=profile.user_out(db, u), onboarded=profile.onboarded(db, u))


@router.post("/auth/telegram", response_model=TelegramAuthOut)
def telegram_sign_in(body: InitIn, request: Request, db: Session = Depends(get_db)):
    _open()
    tg = _verified(body, request, db)
    link = db.scalar(select(TelegramLink).where(TelegramLink.chat_id == tg["id"]))
    u = db.get(User, link.user_id) if link else None
    if u is None or not u.is_active or demo_account_off(u.email):
        return TelegramAuthOut(status="new", firstName=tg.get("first_name"))
    logs.event("login", actor_role=u.role, via="telegram")
    return TelegramAuthOut(status="signed_in", firstName=tg.get("first_name"), auth=_session(request, db, u))


@router.post("/auth/telegram/register", response_model=AuthOut, status_code=201)
def telegram_register(body: RegisterTgIn, request: Request, db: Session = Depends(get_db)):
    """A new person: an account made from the signed Telegram data, after the same consent as on the site."""
    _open()
    tg = _verified(body, request, db)
    if settings.require_consent and not body.consent:
        raise ApiError(422, "Нужно согласие на обработку персональных данных")
    if db.scalar(select(TelegramLink.id).where(TelegramLink.chat_id == tg["id"])):
        raise ApiError(409, "Этот Telegram уже подключён к аккаунту")
    name = (body.name or tg.get("first_name") or "Пользователь").strip()[:120] or "Пользователь"
    u = User(email=webapp.placeholder_email(tg["id"]), name=name, password_hash=webapp.unusable_password(), role="user",
             consent_at=datetime.now(timezone.utc) if body.consent else None,
             consent_version=CONSENT_VERSION if body.consent else None,
             language=lang.normalize(tg.get("language_code")) or lang.current(),  # Telegram's own language, else the page's
             came_from=came_from.clean(body.cameFrom))
    try:
        db.add(u)
        db.flush()
        db.add(TelegramLink(user_id=u.id, chat_id=tg["id"]))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ApiError(409, "Этот Telegram уже подключён к аккаунту") from None
    return _session(request, db, u)


@router.post("/auth/telegram/link", response_model=AuthOut)
def telegram_link_existing(body: LinkTgIn, request: Request, db: Session = Depends(get_db)):
    """«У меня уже есть аккаунт»: the password proves it, then this Telegram is connected to that account."""
    _open()
    tg = _verified(body, request, db)
    email, ip = body.email.strip().lower(), client_ip(request)
    hit(db, [(5, ("login", email, ip)), (50, ("login-account", email)), (60, ("login-ip", ip))])
    u = db.scalar(select(User).where(User.email == email))
    ok = verify_password(body.password, u.password_hash if u else DUMMY_HASH)
    if not u or not ok or not u.is_active or demo_account_off(u.email) or webapp.has_placeholder(u.email):
        raise ApiError(401, "Неверный email или пароль")
    clear(db, "login", email, ip)
    old = db.scalar(select(TelegramLink).where(TelegramLink.user_id == u.id))
    other = db.scalar(select(TelegramLink).where(TelegramLink.chat_id == tg["id"]))
    if other is not None and other.user_id != u.id:  # never leave another account (and its data) without its only way in
        raise ApiError(409, "Этот Telegram уже подключён к другому аккаунту")
    if old is not None:  # one chat per person: the new Telegram replaces the old chat
        db.execute(delete(TelegramPending).where(TelegramPending.user_id == u.id))
        db.delete(old)
    db.flush()
    db.add(TelegramLink(user_id=u.id, chat_id=tg["id"]))
    db.commit()
    return _session(request, db, u)


@router.post("/auth/telegram/email", response_model=Ok)
def telegram_email_code(body: EmailAskTg, request: Request, db: Session = Depends(get_db)):
    """«У меня есть аккаунт» or «войти по почте»: a code goes to the address. The answer is the same whether the address has
    an account or not."""
    _open()
    tg = _verified(body, request, db)
    email = body.email.strip().lower()
    hit(db, [(3, ("tg-email", str(tg["id"]), email)), (5, ("tg-email-chat", str(tg["id"]))), (5, ("tg-email-addr", email)),
             (20, ("tg-email-ip", client_ip(request)))])
    if db.scalar(select(TelegramLink.id).where(TelegramLink.chat_id == tg["id"])):
        raise ApiError(409, "Этот Telegram уже подключён к аккаунту")
    if not webapp.has_placeholder(email) and not demo_account_off(email) and email != DEMO_EMAIL:
        email_codes.send(db, f"tg:{tg['id']}", email)
        db.commit()
    return Ok()


@router.post("/auth/telegram/email/verify", response_model=AuthOut)
def telegram_email_verify(body: EmailVerifyTg, request: Request, db: Session = Depends(get_db)):
    """The code proves the mailbox. With an account on this address, Telegram is connected to it; without one, an account is
    made with this address already proved. An account whose address was never proved (anyone could have typed it at sign-up)
    is taken back from whoever made it: its password, passkeys and sessions are voided, the owner of the mailbox sets a new
    password through «Забыли пароль?»."""
    _open()
    tg = _verified(body, request, db)
    email = body.email.strip().lower()
    hit(db, [(10, ("tg-email-verify", str(tg["id"]))), (30, ("tg-email-verify-ip", client_ip(request)))])
    if db.scalar(select(TelegramLink.id).where(TelegramLink.chat_id == tg["id"])):
        raise ApiError(409, "Этот Telegram уже подключён к аккаунту")
    email_codes.check(db, f"tg:{tg['id']}", email, body.code)
    now = datetime.now(timezone.utc)
    u = db.scalar(select(User).where(User.email == email))
    if u is None:
        if settings.require_consent and not body.consent:
            db.rollback()
            raise ApiError(422, "Нужно согласие на обработку персональных данных")
        name = (body.name or tg.get("first_name") or "Пользователь").strip()[:120] or "Пользователь"
        u = User(email=email, name=name, password_hash=webapp.unusable_password(), role="user", email_verified_at=now,
                 consent_at=now if body.consent else None, consent_version=CONSENT_VERSION if body.consent else None,
                 came_from=came_from.clean(body.cameFrom))
        db.add(u)
    elif not u.is_active or demo_account_off(u.email) or u.email == DEMO_EMAIL:
        db.rollback()
        raise ApiError(400, "Код неверный или устарел")
    else:
        identities.take_back_unproved(db, u)
    try:
        db.flush()
        old = db.scalar(select(TelegramLink).where(TelegramLink.user_id == u.id))
        if old is not None:  # one chat per person: the new Telegram replaces the old chat
            db.execute(delete(TelegramPending).where(TelegramPending.user_id == u.id))
            db.delete(old)
            db.flush()
        db.add(TelegramLink(user_id=u.id, chat_id=tg["id"]))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ApiError(409, "Этот Telegram уже подключён к аккаунту") from None
    return _session(request, db, u)
