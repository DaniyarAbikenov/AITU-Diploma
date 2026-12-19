"""Web push reminders of the weekly challenge. A push carries no payload: the push service of the browser learns only
that there is one, and the service worker shows a fixed text (frontend/sw/sw.js). Signed with VAPID (RFC 8292);
without VAPID_PRIVATE_KEY reminders are off. `python -m app.services.push` prints a new key."""
import base64
import logging
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import httpx
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import ApiError
from app.models import Challenge, PushSubscription, User
from app.services import features

log = logging.getLogger(__name__)

# The address comes from the browser: only the push services of the browsers are ever called (never an address a
# person could point at something else).
HOSTS = ("fcm.googleapis.com", "updates.push.services.mozilla.com", "web.push.apple.com")
SUFFIXES = (".push.services.mozilla.com", ".push.apple.com", ".notify.windows.com")
SEND_HOUR = 19  # the person's local time
PER_USER = 5


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _key() -> ec.EllipticCurvePrivateKey | None:
    raw = settings.vapid_private_key.strip()
    if not raw:
        return None
    value = int.from_bytes(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)), "big")
    return ec.derive_private_key(value, ec.SECP256R1())


def public_key() -> str | None:
    key = _key()
    if key is None:
        return None
    return _b64(key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint))


def new_private_key() -> str:
    number = ec.generate_private_key(ec.SECP256R1()).private_numbers().private_value
    return _b64(number.to_bytes(32, "big"))


def check_endpoint(endpoint: str) -> str:
    u = urlsplit(endpoint)
    host = u.hostname or ""
    if u.scheme != "https" or u.port not in (None, 443) or u.username or not (host in HOSTS or host.endswith(SUFFIXES)):
        raise ApiError(422, "Этот адрес уведомлений не поддерживается")
    return endpoint


def subscribe(db: Session, user: User, endpoint: str) -> None:
    check_endpoint(endpoint)
    db.execute(delete(PushSubscription).where(PushSubscription.endpoint == endpoint))  # one browser, one person
    mine = db.scalars(select(PushSubscription).where(PushSubscription.user_id == user.id)
                      .order_by(PushSubscription.id.desc())).all()
    for old in mine[PER_USER - 1:]:
        db.delete(old)
    db.add(PushSubscription(user_id=user.id, endpoint=endpoint))


def send(endpoint: str, client: httpx.Client) -> int:
    key = _key()
    u = urlsplit(check_endpoint(endpoint))
    token = jwt.encode({"aud": f"{u.scheme}://{u.netloc}", "exp": int(time.time()) + 3600, "sub": settings.vapid_subject},
                       key, algorithm="ES256")
    return client.post(endpoint, headers={"Authorization": f"vapid t={token}, k={public_key()}", "TTL": "86400",
                                          "Content-Length": "0"}).status_code


def remind(db: Session, now: datetime | None = None) -> int:
    """One reminder a day, in the evening, while a challenge runs, and one the day after it ends."""
    if _key() is None:
        return 0
    challenge_state = features.state(db, "challenge")
    now = now or datetime.now(timezone.utc)
    sent = 0
    rows = db.execute(select(PushSubscription, Challenge, User)
                      .join(Challenge, Challenge.user_id == PushSubscription.user_id)
                      .join(User, User.id == PushSubscription.user_id)).all()
    with httpx.Client(timeout=10) as client:
        for sub, challenge, user in rows:
            if not features.sees(challenge_state, user):  # the challenge is closed for this person
                continue
            local = now.astimezone(ZoneInfo(user.timezone or "Asia/Almaty"))
            today = local.date()
            if local.hour < SEND_HOUR or sub.last_sent == today or today > challenge.starts_on + timedelta(days=7):
                continue
            try:
                status = send(sub.endpoint, client)
            except (httpx.HTTPError, ApiError):
                log.warning("a push reminder could not be sent")
                continue
            if status in (404, 410):  # the browser dropped the subscription
                db.delete(sub)
            elif status < 300:
                sub.last_sent = today
                sent += 1
    db.commit()
    return sent


if __name__ == "__main__":
    print(new_private_key())
