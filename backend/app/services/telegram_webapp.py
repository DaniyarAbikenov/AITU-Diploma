"""Telegram Mini App sign-in: the check of `initData` (https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app)
and the account that a first visit creates. The bot token never leaves the server: only the signature is compared here."""
import hashlib
import hmac
import json
import secrets
import time
from urllib.parse import parse_qsl

from app.core.config import settings

MAX_AGE = 3600  # initData older than this is refused: a stolen copy is of little use
PLACEHOLDER_DOMAIN = "telegram.invalid"  # RFC 2606: nobody owns it, so it never meets a real address and no letter goes to it


class BadInitData(Exception):
    pass


def verify(raw: str, now: float | None = None) -> dict:
    """The Telegram user of a signed initData: {id, first_name, ...}. Raises BadInitData for anything else."""
    if not raw or len(raw) > 4096 or not settings.telegram_token:
        raise BadInitData("empty")
    pairs = dict(parse_qsl(raw, keep_blank_values=True))
    given = pairs.pop("hash", "")
    check = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret = hmac.new(b"WebAppData", settings.telegram_token.encode(), hashlib.sha256).digest()
    expected = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, given):
        raise BadInitData("signature")
    try:
        age = (now if now is not None else time.time()) - int(pairs["auth_date"])
        user = json.loads(pairs["user"])
        user["id"] = int(user["id"])
    except (KeyError, ValueError, TypeError):
        raise BadInitData("fields") from None
    if age > MAX_AGE or age < -60:
        raise BadInitData("expired")
    if user.get("is_bot"):
        raise BadInitData("bot")
    return user


def placeholder_email(tg_id: int) -> str:
    return f"tg-{tg_id}@{PLACEHOLDER_DOMAIN}"


def has_placeholder(email: str) -> bool:
    return email.endswith("@" + PLACEHOLDER_DOMAIN)


def unusable_password() -> str:
    """A password nobody knows: the account is entered through Telegram until the person adds an e-mail and sets one."""
    from app.core.security import hash_password

    return hash_password(secrets.token_urlsafe(48))
