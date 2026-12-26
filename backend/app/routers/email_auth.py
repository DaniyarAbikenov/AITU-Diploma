"""Proof of the e-mail address and the forgotten password. Both work through a one-time link from a letter, so both need the
mail switch (admin → mail) on. Nothing here says whether an address has an account."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core import logs, passwords
from app.core.config import DEMO_EMAIL, demo_account_off
from app.core.db import get_db
from app.core.errors import ApiError
from app.core.ratelimit import client_ip, hit
from app.core.security import check_origin, current_user, hash_password, revoke_sessions
from app.models import EmailToken, User
from app.schemas import ForgotIn, Ok, ResetIn, TokenIn
from app.services import email_tokens as tokens
from app.services import mail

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
    """Sets a new password and ends every session of the person (the new password is then used to sign in). Opening the
    link proves the address, so it is marked as proved."""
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
    revoke_sessions(db, u.id)
    try:
        mail.enqueue(db, u.email, "password_changed", lang=u.language or "ru", user_id=u.id, params={"name": u.name})
    except mail.MailError:
        pass
    db.commit()
    logs.event("password_reset_done")
    return Ok()
