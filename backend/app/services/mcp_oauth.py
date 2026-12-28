"""Connecting an outside AI client through a sign-in page instead of a pasted token (ADR-0013, MCP authorization):
the client registers itself, sends the person to the consent page, gets a one-time code and swaps it (with its PKCE
secret) for the same personal token the person could have made by hand. The token is the one of services/mcp_tokens:
the same scopes, end date, journal and revoke. No refresh tokens: when it ends, the client asks again.

Only a client's exact registered address may receive a code, and only S256 PKCE is accepted, so a stolen code is
useless without the secret that never left the client."""
import base64
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qsl, urlencode, urlparse, urlsplit

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import ApiError
from app.models import OauthClient, OauthCode, User
from app.services import mcp_tokens

CODE_MINUTES = 10
MAX_URIS = 5
LOCAL = ("localhost", "127.0.0.1", "[::1]")


def base_url(seen: str) -> str:
    """The site's public address: APP_URL when set, otherwise the one this request came to."""
    return settings.app_url or seen.rstrip("/")


def resource_metadata_url(seen: str) -> str:
    return f"{base_url(seen)}/.well-known/oauth-protected-resource"


class OauthError(Exception):
    """An error in the words of RFC 6749 for the token endpoint (not the app's own problem format)."""

    def __init__(self, error: str, description: str = ""):
        self.error, self.description = error, description


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _hash(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def _valid_uri(uri: object) -> bool:
    if not isinstance(uri, str) or len(uri) > 500 or any(c.isspace() or not c.isprintable() for c in uri):
        return False
    parts = urlsplit(uri)
    if parts.fragment or not parts.hostname:
        return False
    if parts.scheme == "https":
        return True
    return parts.scheme == "http" and parts.hostname in ("localhost", "127.0.0.1", "::1")  # a client on the person's machine


def _plain(text: object, default: str) -> str:
    clean = " ".join("".join(ch if ch.isprintable() else " " for ch in str(text or "")).split())[:60]
    return clean or default


def register(db: Session, body: dict) -> dict:
    uris = body.get("redirect_uris")
    if not isinstance(uris, list) or not 1 <= len(uris) <= MAX_URIS or not all(_valid_uri(x) for x in uris):
        raise OauthError("invalid_redirect_uri", "Нужен от 1 до 5 адресов https (или http://localhost)")
    method = body.get("token_endpoint_auth_method", "none")
    if method != "none":
        raise OauthError("invalid_client_metadata", "Поддерживаются только клиенты без секрета (PKCE)")
    c = OauthClient(client_id="mcpc_" + secrets.token_urlsafe(18), name=_plain(body.get("client_name"), "ИИ-клиент"),
                    redirect_uris=list(dict.fromkeys(uris)))
    db.add(c)
    db.flush()
    return {"client_id": c.client_id, "client_name": c.name, "redirect_uris": c.redirect_uris,
            "token_endpoint_auth_method": "none", "grant_types": ["authorization_code"], "response_types": ["code"]}


def client_for(db: Session, client_id: str, redirect_uri: str) -> OauthClient:
    """The client, only when this exact address was registered: otherwise the page shows an error and never redirects."""
    c = db.scalar(select(OauthClient).where(OauthClient.client_id == client_id))
    if c is None or redirect_uri not in c.redirect_uris:
        raise ApiError(400, "Клиент или адрес возврата не найдены: подключение нужно начать заново в самом клиенте")
    return c


def _back(uri: str, **params: str) -> str:
    parts = urlparse(uri)
    query = urlencode([*parse_qsl(parts.query), *[(k, v) for k, v in params.items() if v]])
    return parts._replace(query=query).geturl()


def deny(db: Session, client_id: str, redirect_uri: str, state: str) -> str:
    client_for(db, client_id, redirect_uri)
    return _back(redirect_uri, error="access_denied", state=state)


def approve(db: Session, u: User, client_id: str, redirect_uri: str, state: str, challenge: str, method: str,
            chosen: list[str], days: int) -> str:
    client_for(db, client_id, redirect_uri)
    if method != "S256" or not 43 <= len(challenge) <= 128:
        raise ApiError(400, "Клиент не передал защиту PKCE (S256): подключение отклонено")
    chosen = [s for s in mcp_tokens.scopes() if s in set(chosen)]
    if not chosen:
        raise ApiError(422, "Выберите хотя бы одно, что можно показывать")
    if days not in mcp_tokens.DAYS:
        raise ApiError(422, "Срок токена: 30, 90 или 365 дней")
    code = secrets.token_urlsafe(32)
    db.add(OauthCode(user_id=u.id, client_id=client_id, code_hash=_hash(code), redirect_uri=redirect_uri,
                     code_challenge=challenge, scopes=chosen, days=days,
                     expires_at=_now() + timedelta(minutes=CODE_MINUTES)))
    db.flush()
    return _back(redirect_uri, code=code, state=state)


def exchange(db: Session, client_id: str, code: str, redirect_uri: str, verifier: str) -> dict:
    row = db.scalar(select(OauthCode).where(OauthCode.code_hash == _hash(code)))
    bad = OauthError("invalid_grant", "Код не подходит или уже использован")
    if row is None or row.used_at is not None:
        raise bad
    row.used_at = _now()  # spent by the first try, right or wrong
    db.flush()
    expires = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=timezone.utc)
    if expires <= _now() or row.client_id != client_id or row.redirect_uri != redirect_uri:
        raise bad
    seen = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    if not secrets.compare_digest(seen, row.code_challenge):
        raise bad
    u = db.get(User, row.user_id)
    client = db.scalar(select(OauthClient).where(OauthClient.client_id == client_id))
    if u is None or client is None:
        raise bad
    try:
        t, raw = mcp_tokens.create(db, u, client.name, row.scopes, row.days)
    except ApiError as e:
        raise OauthError("invalid_request", e.detail) from e
    return {"access_token": raw, "token_type": "Bearer", "expires_in": int((t.expires_at - _now()).total_seconds()) if
            t.expires_at.tzinfo else row.days * 86400}
