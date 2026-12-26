"""Sign-in with an outside provider (Google) by the authorization-code flow with PKCE.

The browser is sent to the provider with `state` (also kept in a cookie of the browser that started, so a link someone else
made cannot sign a victim in to the attacker's account), a `nonce` and the hash of a PKCE verifier. What comes back is a
one-time code, which the server itself exchanges at the provider over TLS for an ID token; the token's signature, issuer,
audience, expiry and nonce are checked here. Only an address the provider calls verified is ever used."""
import base64
import hashlib
import logging
import secrets
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import httpx
import jwt
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import ApiError
from app.models import OAuthState

log = logging.getLogger("app.oauth")
TTL = timedelta(minutes=10)
TIMEOUT = 10.0


@dataclass(frozen=True)
class Provider:
    key: str
    title: str
    authorize: str
    token: str
    jwks: str
    issuers: tuple[str, ...]
    scope: str = "openid email profile"


GOOGLE = Provider("google", "Google", "https://accounts.google.com/o/oauth2/v2/auth", "https://oauth2.googleapis.com/token",
                  "https://www.googleapis.com/oauth2/v3/certs", ("https://accounts.google.com", "accounts.google.com"))
PROVIDERS = {GOOGLE.key: GOOGLE}


def _creds(p: Provider) -> tuple[str, str]:
    return getattr(settings, f"{p.key}_client_id"), getattr(settings, f"{p.key}_client_secret")


def enabled(key: str) -> bool:
    p = PROVIDERS.get(key)
    return bool(p and all(_creds(p)) and settings.app_url)


def available() -> list[str]:
    return [k for k in PROVIDERS if enabled(k)]


def provider(key: str) -> Provider:
    if not enabled(key):
        raise ApiError(404, "Не найдено")
    return PROVIDERS[key]


def redirect_uri(p: Provider) -> str:
    return f"{settings.app_url}/api/v1/auth/oauth/{p.key}/callback"


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _prune(db: Session) -> None:
    db.execute(delete(OAuthState).where(OAuthState.expires_at < _now()))


def begin(db: Session, p: Provider, link_user_id: int | None = None) -> tuple[str, str]:
    """(address to send the browser to, value for the browser's cookie). The caller commits."""
    _prune(db)
    state, nonce, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(24), secrets.token_urlsafe(48)
    db.add(OAuthState(kind="start", state_hash=_hash(state), provider=p.key, nonce=nonce, verifier=verifier,
                      link_user_id=link_user_id, expires_at=_now() + TTL))
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    query = urlencode({"client_id": _creds(p)[0], "redirect_uri": redirect_uri(p), "response_type": "code", "scope": p.scope,
                       "state": state, "nonce": nonce, "code_challenge": challenge, "code_challenge_method": "S256",
                       "prompt": "select_account"})
    return f"{p.authorize}?{query}", state


def take_state(db: Session, p: Provider, state: str, cookie: str | None) -> OAuthState:
    """The trip this browser started: the state of the address and of the cookie must be the same and live. Spent at once."""
    row = db.scalar(select(OAuthState).where(OAuthState.state_hash == _hash(state or ""), OAuthState.kind == "start",
                                             OAuthState.provider == p.key).with_for_update())
    if row is None:
        raise ApiError(400, "Вход не удался")
    db.delete(row)
    exp = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=timezone.utc)
    if exp < _now() or not cookie or not secrets.compare_digest(cookie, state):
        db.commit()
        raise ApiError(400, "Вход не удался")
    return row


@dataclass(frozen=True)
class Claims:
    subject: str
    email: str
    name: str | None


_jwks: dict[str, tuple[float, dict]] = {}


def _keys(p: Provider) -> dict:
    at, keys = _jwks.get(p.key, (0.0, {}))
    if time.time() - at > 3600 or not keys:
        r = httpx.get(p.jwks, timeout=TIMEOUT)
        r.raise_for_status()
        keys = r.json()
        _jwks[p.key] = (time.time(), keys)
    return keys


def check_id_token(p: Provider, token: str, nonce: str, keys: dict) -> Claims:
    """The signature, issuer, audience, expiry and nonce of the ID token; a verified address is required."""
    try:
        kid = jwt.get_unverified_header(token).get("kid")
        jwk = next((k for k in keys.get("keys", []) if k.get("kid") == kid), None)
        if jwk is None:
            raise jwt.InvalidTokenError("unknown key")
        data = jwt.decode(token, jwt.PyJWK(jwk).key, algorithms=["RS256"], audience=_creds(p)[0],
                          options={"require": ["exp", "iat", "iss", "sub", "aud"]})
    except jwt.PyJWTError:
        raise ApiError(400, "Вход не удался") from None
    if data.get("iss") not in p.issuers or not secrets.compare_digest(str(data.get("nonce", "")), nonce):
        raise ApiError(400, "Вход не удался")
    email = str(data.get("email") or "").strip().lower()
    if not email or data.get("email_verified") not in (True, "true"):
        raise ApiError(400, "Google не подтвердил адрес этой почты", code="unverified")
    return Claims(subject=str(data["sub"]), email=email, name=(str(data["name"]).strip()[:120] if data.get("name") else None))


def fetch_claims(p: Provider, code: str, state: OAuthState) -> Claims:
    """The one place that talks to the provider: exchanges the code (with the PKCE verifier and the secret) and checks the token."""
    cid, secret = _creds(p)
    try:
        r = httpx.post(p.token, timeout=TIMEOUT, data={"grant_type": "authorization_code", "code": code, "client_id": cid,
                       "client_secret": secret, "redirect_uri": redirect_uri(p), "code_verifier": state.verifier})
        r.raise_for_status()
        token = r.json()["id_token"]
        return check_id_token(p, token, state.nonce or "", _keys(p))
    except ApiError:
        raise
    except (httpx.HTTPError, KeyError, ValueError) as exc:
        log.warning("%s sign-in failed: %s", p.key, type(exc).__name__)
        raise ApiError(400, "Вход не удался") from None


def new_ticket(db: Session, p: Provider, c: Claims) -> str:
    """A new person the provider vouches for: they still give the consent. The one-time ticket is kept as a hash."""
    ticket = secrets.token_urlsafe(32)
    db.add(OAuthState(kind="signup", state_hash=_hash(ticket), provider=p.key, subject=c.subject, email=c.email, name=c.name,
                      expires_at=_now() + TTL))
    return ticket


def take_ticket(db: Session, ticket: str) -> OAuthState:
    row = db.scalar(select(OAuthState).where(OAuthState.state_hash == _hash(ticket), OAuthState.kind == "signup").with_for_update())
    if row is None:
        raise ApiError(400, "Ссылка устарела. Войдите ещё раз.")
    exp = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=timezone.utc)
    if exp < _now():
        db.delete(row)
        db.commit()
        raise ApiError(400, "Ссылка устарела. Войдите ещё раз.")
    return row
