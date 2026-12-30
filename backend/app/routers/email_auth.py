"""Proof of the e-mail address and the forgotten password. Both work through a one-time link from a letter, so both need the
mail switch (admin → mail) on. Nothing here says whether an address has an account."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import logs, passwords
from app.core.config import DEMO_EMAIL, demo_account_off
from app.core.db import get_db
from app.core.errors import ApiError
from app.core.ratelimit import client_ip, hit
from app.core.security import check_origin, current_user, hash_password
from app.models import EmailCode, EmailToken, User
from app.schemas import CodeIn, EmailIn, ForgotIn, Ok, ResetIn, TokenIn
from app.services import account_merge, email_codes, identities, mail
from app.services import email_tokens as tokens
from app.services import telegram_webapp as webapp

router = APIRouter(tags=["auth"])


@router.post("/auth/email/send", response_model=Ok)
def send_confirmation(request: Request, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """«Отправить письмо ещё раз»."""
    check_origin(request)
    if u.email_verified_at is not None:
        return Ok()
    hit(db, [(3, ("email-send", str(u.id))), (20, ("email-send-ip", client_ip(request)))])
    if not tokens.can_mail(u):
        raise ApiError(409, "У аккаунта нет почты. Добавьте её в профиле.")
    if not tokens.send(db, u, "confirm"):
        raise ApiError(409, "Отправка писем сейчас выключена. Попробуйте позже.")
    db.commit()
    return Ok()


@router.post("/auth/email/confirm", response_model=Ok)
def confirm_email(body: TokenIn, request: Request, db: Session = Depends(get_db)):
    """The link may be opened in another browser than the one the person signed in with, so no sign-in is needed."""
    check_origin(request)
    hit(db, [(20, ("email-confirm-ip", client_ip(request)))])
    u = tokens.spend(db, body.token, "confirm")
    u.email_verified_at = u.email_verified_at or datetime.now(timezone.utc)
    db.commit()
    logs.event("email_verified")
    return Ok()


@router.post("/auth/password/forgot", response_model=Ok)
def forgot_password(body: ForgotIn, request: Request, db: Session = Depends(get_db)):
    """Always the same answer: whether the address has an account is not told."""
    check_origin(request)
    email, ip = body.email.strip().lower(), client_ip(request)
    hit(db, [(3, ("forgot", email, ip)), (5, ("forgot-account", email)), (20, ("forgot-ip", ip))])
    u = db.scalar(select(User).where(User.email == email))
    if u is not None and u.is_active and u.email != DEMO_EMAIL and not demo_account_off(u.email) and tokens.send(db, u, "reset"):
        db.commit()
        logs.event("password_reset_asked")
    return Ok()


@router.post("/auth/password/reset", response_model=Ok)
def reset_password(body: ResetIn, request: Request, db: Session = Depends(get_db)):
    """Sets a new password and closes every other way in (the new password is then used to sign in). Opening the link
    proves the address, so it is marked as proved."""
    check_origin(request)
    hit(db, [(10, ("reset-ip", client_ip(request)))])
    u = tokens.spend(db, body.token, "reset")
    if why := passwords.problem_with(body.password, u.email):
        db.rollback()  # the link stays valid: the person tries another password
        raise ApiError(422, why)
    u.password_hash = hash_password(body.password)
    u.must_change_password = False
    u.email_verified_at = u.email_verified_at or datetime.now(timezone.utc)
    db.execute(delete(EmailToken).where(EmailToken.user_id == u.id))
    identities.close_other_doors(db, u)
    try:
        mail.enqueue(db, u.email, "password_changed", lang=u.language or "ru", user_id=u.id, params={"name": u.name})
    except mail.MailError:
        pass
    db.commit()
    logs.event("password_reset_done")
    return Ok()


@router.post("/me/email", response_model=Ok)
def ask_email(body: EmailIn, request: Request, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """«Добавить почту» for an account made in Telegram: a code goes to the typed address. The address of an empty account
    may be taken over: the code proves the mailbox, and that account goes (services/account_merge.py)."""
    check_origin(request)
    if not webapp.has_placeholder(u.email):
        raise ApiError(409, "У аккаунта уже есть почта")
    email = body.email.strip().lower()
    hit(db, [(3, ("me-email", str(u.id), email)), (5, ("me-email-user", str(u.id))), (20, ("me-email-ip", client_ip(request)))])
    if webapp.has_placeholder(email) or email == DEMO_EMAIL:
        raise ApiError(422, "Введите настоящую почту")
    other = db.scalar(select(User).where(User.email == email))
    if other is not None and not account_merge.gives_way(db, u, other):
        raise ApiError(409, "Эта почта уже привязана к другому аккаунту. Войдите в него на сайте и нажмите «Привязать Telegram»: бот предложит объединить аккаунты.")
    email_codes.send(db, f"me:{u.id}", email, u.language or "ru")
    db.commit()
    return Ok()


@router.post("/me/email/verify", response_model=Ok)
def verify_email(body: CodeIn, request: Request, u: User = Depends(current_user), db: Session = Depends(get_db)):
    check_origin(request)
    if not webapp.has_placeholder(u.email):
        raise ApiError(409, "У аккаунта уже есть почта")
    hit(db, [(10, ("me-email-verify", str(u.id)))])
    row_email = db.scalar(select(EmailCode.email).where(EmailCode.key == f"me:{u.id}"))
    email_codes.check(db, f"me:{u.id}", row_email or "", body.code)
    other = db.scalar(select(User).where(User.email == row_email))
    if other is not None and not account_merge.take_place(db, u, other):
        db.rollback()
        db.refresh(u)  # the cache reads who asked after the answer (core/respcache.py)
        raise ApiError(409, "Эта почта уже привязана к другому аккаунту. Войдите в него на сайте и нажмите «Привязать Telegram»: бот предложит объединить аккаунты.")
    u.email, u.email_verified_at = row_email, datetime.now(timezone.utc)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        db.refresh(u)
        raise ApiError(409, "Эта почта уже привязана к другому аккаунту.") from None
    return Ok()
