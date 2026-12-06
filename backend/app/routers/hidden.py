"""An administrator-only endpoint that is not published in OpenAPI or the docs (include_in_schema=False).

The unusual path is only a convenience, not protection: the route sits behind the same sign-in and role check as the
rest of the staff API (an admin session is required for the answer), every call is written to the audit log and to the
server log, and a call by anyone else is refused and logged too."""
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db
from app.core.errors import ApiError
from app.core.ratelimit import client_ip, hit
from app.core.roles import ADMIN, audit
from app.core.security import principal
from app.models import AuthSession, User

router = APIRouter(tags=["admin"])
log = logging.getLogger("app.hidden")
PATH = "/who-is-boss-4467"


@router.get(PATH, include_in_schema=False)
def who_is_boss(request: Request, who: User = Depends(principal), db: Session = Depends(get_db)):
    """Who runs the system: the signed-in administrator, the other active administrators and a short state of the system."""
    ip, rid = client_ip(request), getattr(request.state, "request_id", "-")
    hit(db, [(30, ("boss", str(who.id), ip))])  # a probe cannot be repeated without end
    if who.role != ADMIN:
        audit(db, who, "boss_endpoint_denied", None, f"ip={ip}")
        db.commit()
        log.warning("who-is-boss refused: user=%s role=%s ip=%s request=%s", who.id, who.role, ip, rid)
        raise ApiError(403, "Недостаточно прав")
    audit(db, who, "boss_endpoint", None, f"ip={ip}")
    db.commit()
    log.info("who-is-boss: admin=%s ip=%s request=%s", who.id, ip, rid)
    admins = db.scalars(select(User).where(User.role == ADMIN, User.is_active.is_(True)).order_by(User.id)).all()
    by_role = dict(db.execute(select(User.role, func.count()).group_by(User.role)).all())
    now = datetime.now(timezone.utc)
    live = db.scalar(select(func.count()).select_from(AuthSession).where(AuthSession.expires_at > now))
    return {
        "you": {"id": who.id, "name": who.name, "email": who.email, "role": who.role},
        "admins": [{"id": a.id, "name": a.name, "email": a.email} for a in admins],
        "system": {"environment": "production" if settings.production else "development", "time": now.isoformat(),
                   "users": by_role, "activeSessions": live, "modelVersion": settings.model_version,
                   "demoEnabled": settings.seed_demo, "docs": settings.enable_docs},
    }
