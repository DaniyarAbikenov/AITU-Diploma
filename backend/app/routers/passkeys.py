"""Sign-in with a passkey (Face ID, fingerprint, screen lock). Everything answers 404 until PASSKEYS_ENABLED. A passkey is added
by a signed-in person and then signs them in without a password; the session is the usual cookie."""
from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import logs
from app.core.config import demo_account_off, settings
from app.core.db import get_db
from app.core.errors import ApiError
from app.core.ratelimit import client_ip, hit
from app.core.security import check_origin, current_user, device_label, sign_in
from app.models import PasskeyCredential, User
from app.schemas import AuthOut, Ok
from app.services import passkeys, profile

router = APIRouter(tags=["passkeys"])


class PasskeyOut(BaseModel):
    id: int
    name: str
    createdAt: str
    lastUsedAt: str | None = None


class PasskeysOut(BaseModel):
    enabled: bool  # false: the feature is off on this server, the screen shows nothing about passkeys
    items: list[PasskeyOut] = []


class OptionsOut(BaseModel):
    challengeId: str
    options: dict[str, Any]  # the browser's PublicKeyCredential...Options as they come from the server


class CredentialIn(BaseModel):
    """What `navigator.credentials` returned, as the browser's JSON; the checks are the library's."""
    challengeId: str = Field(max_length=64)
    credential: dict[str, Any]
    name: str = Field(default="", max_length=80)


def _open() -> None:
    if not settings.passkeys_enabled:
        raise ApiError(404, "Не найдено")


def _out(r: PasskeyCredential) -> PasskeyOut:
    return PasskeyOut(id=r.id, name=r.name, createdAt=r.created_at.isoformat(),
                      lastUsedAt=r.last_used_at.isoformat() if r.last_used_at else None)


@router.get("/auth/passkeys", response_model=PasskeysOut)
def list_passkeys(u: User = Depends(current_user), db: Session = Depends(get_db)):
    if not settings.passkeys_enabled:
        return PasskeysOut(enabled=False)
    rows = db.scalars(select(PasskeyCredential).where(PasskeyCredential.user_id == u.id).order_by(PasskeyCredential.id)).all()
    return PasskeysOut(enabled=True, items=[_out(r) for r in rows])


@router.post("/auth/passkeys/options", response_model=OptionsOut)
def add_options(request: Request, u: User = Depends(current_user), db: Session = Depends(get_db)):
    _open()
    hit(db, [(20, ("passkey-add", str(u.id)))])
    cid, options = passkeys.registration_options(db, u)
    return OptionsOut(challengeId=cid, options=options)


@router.post("/auth/passkeys", response_model=PasskeyOut, status_code=201)
def add_passkey(body: CredentialIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    _open()
    return _out(passkeys.register(db, u, body.challengeId, body.credential, body.name))


@router.delete("/auth/passkeys/{passkey_id}", response_model=Ok)
def remove_passkey(passkey_id: int, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Another person's id answers 404, never 403."""
    _open()
    row = db.get(PasskeyCredential, passkey_id)
    if row is None or row.user_id != u.id:
        raise ApiError(404, "Ключ не найден")
    db.delete(row)
    db.commit()
    return Ok()


@router.post("/auth/passkey/options", response_model=OptionsOut)
def login_options(request: Request, db: Session = Depends(get_db)):
    _open()
    check_origin(request)
    hit(db, [(30, ("passkey-options-ip", client_ip(request)))])
    cid, options = passkeys.login_options(db)
    return OptionsOut(challengeId=cid, options=options)


@router.post("/auth/passkey/login", response_model=AuthOut)
def login_with_passkey(body: CredentialIn, request: Request, db: Session = Depends(get_db)):
    _open()
    check_origin(request)
    hit(db, [(20, ("passkey-login-ip", client_ip(request)))])
    u = passkeys.login(db, body.challengeId, body.credential)
    if not u.is_active or demo_account_off(u.email):
        raise ApiError(401, "Ключ не подтвердился. Попробуйте ещё раз.")
    request.state.actor = {"id": u.id, "role": u.role}
    logs.user_id.set(u.id)
    logs.event("login", actor_role=u.role, via="passkey")
    return AuthOut(csrf=sign_in(request, db, u.id, device_label(request)), user=profile.user_out(db, u),
                   onboarded=profile.onboarded(db, u))
