"""Passkeys (WebAuthn): the options the device gets and the check of what it signs. The challenge is kept in the database
and spent on the first answer, so a recorded answer is useless. Only the public key is stored."""
import json
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

from sqlalchemy import delete, select
from sqlalchemy.orm import Session
from webauthn import (
    generate_authentication_options,
    generate_registration_options,
    options_to_json,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers import base64url_to_bytes, bytes_to_base64url
from webauthn.helpers.exceptions import InvalidAuthenticationResponse, InvalidRegistrationResponse
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from app.core.config import settings
from app.core.errors import ApiError
from app.models import PasskeyChallenge, PasskeyCredential, User

CHALLENGE_TTL = timedelta(minutes=5)
MAX_PER_USER = 10
RP_NAME = "Navigator"


def origins() -> list[str]:
    return settings.passkey_origins or ([settings.app_url] if settings.app_url else list(settings.cors_origins))


def rp_id() -> str:
    return settings.passkey_rp_id or (urlparse(origins()[0]).hostname or "localhost")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _keep(db: Session, challenge: bytes, purpose: str, user_id: int | None) -> str:
    db.execute(delete(PasskeyChallenge).where(PasskeyChallenge.expires_at < _now()))
    row = PasskeyChallenge(id=secrets.token_hex(16), challenge=challenge, purpose=purpose, user_id=user_id,
                           expires_at=_now() + CHALLENGE_TTL)
    db.add(row)
    db.commit()
    return row.id


def _spend(db: Session, challenge_id: str, purpose: str, user_id: int | None) -> bytes:
    """The challenge of this request, removed at once whatever happens next."""
    row = db.get(PasskeyChallenge, challenge_id)
    if row is None:
        raise ApiError(400, "Ключ не подтвердился. Попробуйте ещё раз.")
    db.delete(row)
    db.commit()
    expires = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=timezone.utc)
    if row.purpose != purpose or row.user_id != user_id or expires < _now():
        raise ApiError(400, "Ключ не подтвердился. Попробуйте ещё раз.")
    return row.challenge


def registration_options(db: Session, u: User) -> tuple[str, dict]:
    have = db.scalars(select(PasskeyCredential).where(PasskeyCredential.user_id == u.id)).all()
    if len(have) >= MAX_PER_USER:
        raise ApiError(409, "Ключей уже слишком много. Удалите ненужные.")
    opts = generate_registration_options(
        rp_id=rp_id(), rp_name=RP_NAME, user_id=str(u.id).encode(), user_name=u.email, user_display_name=u.name or u.email,
        exclude_credentials=[PublicKeyCredentialDescriptor(id=c.credential_id) for c in have],
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.REQUIRED, user_verification=UserVerificationRequirement.REQUIRED),
    )
    return _keep(db, opts.challenge, "register", u.id), json.loads(options_to_json(opts))


def register(db: Session, u: User, challenge_id: str, credential: dict, name: str) -> PasskeyCredential:
    challenge = _spend(db, challenge_id, "register", u.id)
    try:
        v = verify_registration_response(credential=credential, expected_challenge=challenge, expected_rp_id=rp_id(),
                                         expected_origin=origins(), require_user_verification=True)
    except (InvalidRegistrationResponse, ValueError, KeyError, TypeError):
        raise ApiError(400, "Ключ не подтвердился. Попробуйте ещё раз.") from None
    if db.scalar(select(PasskeyCredential.id).where(PasskeyCredential.credential_id == v.credential_id)):
        raise ApiError(409, "Этот ключ уже добавлен.")
    row = PasskeyCredential(user_id=u.id, credential_id=v.credential_id, public_key=v.credential_public_key,
                            sign_count=v.sign_count, name=(name.strip() or "Этот телефон")[:80])
    db.add(row)
    db.commit()
    return row


def login_options(db: Session) -> tuple[str, dict]:
    opts = generate_authentication_options(rp_id=rp_id(), user_verification=UserVerificationRequirement.REQUIRED)
    return _keep(db, opts.challenge, "login", None), json.loads(options_to_json(opts))


def login(db: Session, challenge_id: str, credential: dict) -> User:
    challenge = _spend(db, challenge_id, "login", None)
    try:
        raw = base64url_to_bytes(str(credential.get("rawId") or credential.get("id")))
    except Exception:
        raise ApiError(400, "Ключ не подтвердился. Попробуйте ещё раз.") from None
    row = db.scalar(select(PasskeyCredential).where(PasskeyCredential.credential_id == raw))
    if row is None:
        raise ApiError(401, "Этот ключ не найден. Войдите по почте и паролю и добавьте его заново.")
    try:
        v = verify_authentication_response(credential=credential, expected_challenge=challenge, expected_rp_id=rp_id(),
                                           expected_origin=origins(), credential_public_key=row.public_key,
                                           credential_current_sign_count=row.sign_count, require_user_verification=True)
    except (InvalidAuthenticationResponse, ValueError, KeyError, TypeError):
        raise ApiError(401, "Ключ не подтвердился. Попробуйте ещё раз.") from None
    row.sign_count, row.last_used_at = v.new_sign_count, _now()
    u = db.get(User, row.user_id)
    db.commit()
    if u is None:
        raise ApiError(401, "Ключ не подтвердился. Попробуйте ещё раз.")
    return u


def credential_id_text(row: PasskeyCredential) -> str:
    return bytes_to_base64url(row.credential_id)
