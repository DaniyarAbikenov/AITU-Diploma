"""Attempt limits kept in the database, so they hold across restarts and several instances.

Keys never contain an address in clear text: they are keyed hashes."""
import hashlib
import hmac
from datetime import datetime, timedelta, timezone

from fastapi import Request
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core import logs
from app.core.config import settings
from app.core.errors import ApiError
from app.models import RateCounter

WINDOW = timedelta(minutes=15)


def client_ip(request: Request) -> str:
    """The peer address. Behind a trusted proxy (TRUSTED_PROXY=1) the last X-Forwarded-For entry, the one it added."""
    if settings.trusted_proxy:
        chain = [x.strip() for x in request.headers.get("x-forwarded-for", "").split(",") if x.strip()]
        if chain:
            return chain[-1]
    return request.client.host if request.client else "unknown"


def _key(*parts: str) -> str:
    return hmac.new(settings.jwt_secret.encode(), "|".join(parts).encode(), hashlib.sha256).hexdigest()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def hit(db: Session, limits: list[tuple[int, tuple[str, ...]]]) -> None:
    """Count one attempt against every (limit, key parts); 429 when any limit is already used up."""
    if not settings.rate_limit:
        return
    now, retry = _now(), 0
    db.execute(delete(RateCounter).where(RateCounter.started_at < now - WINDOW))
    for limit, parts in limits:
        k = _key(*parts)
        row = db.scalar(select(RateCounter).where(RateCounter.key == k).with_for_update())
        if row is None:
            row = RateCounter(key=k, hits=0, started_at=now)
            db.add(row)
        started = row.started_at if row.started_at.tzinfo else row.started_at.replace(tzinfo=timezone.utc)
        if row.hits >= limit:
            retry = max(retry, int((started + WINDOW - now).total_seconds()) + 1)
        row.hits += 1
        db.flush()
    db.commit()
    if retry:
        logs.event("rate_limited", reason=str(limits[0][1][0]))
        raise ApiError(429, "Слишком много попыток. Попробуйте позже.", headers={"Retry-After": str(retry)})


def clear(db: Session, *parts: str) -> None:
    if settings.rate_limit:
        db.execute(delete(RateCounter).where(RateCounter.key == _key(*parts)))
        db.commit()
