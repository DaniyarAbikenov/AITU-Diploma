"""Roles. Checked on the server for every request: see core/security.current_user (operator is read-only, observer has
no own data) and the `require` dependency below for the staff endpoints."""
from fastapi import Depends
from sqlalchemy.orm import Session

from app.core import logs
from app.core.errors import ApiError
from app.core.security import principal
from app.models import AuditLog, User

ADMIN, OPERATOR, USER, OBSERVER = "admin", "operator", "user", "observer"
ROLES = (ADMIN, OPERATOR, USER, OBSERVER)
SELF_REGISTER = (USER, OBSERVER)  # what a person may choose for themselves when signing up


def require(*roles: str):
    """Dependency: the signed-in person must have one of the roles."""
    def dep(who: User = Depends(principal)) -> User:
        if who.role not in roles:
            raise ApiError(403, "Недостаточно прав")
        return who
    return dep


def audit(db: Session, who: User, action: str, subject_id: int | None = None, detail: str | None = None) -> None:
    """Adds a row; the caller commits together with its own change."""
    db.add(AuditLog(actor_id=who.id, actor_role=who.role, action=action, subject_id=subject_id,
                    detail=(detail or None) and detail[:400]))
    logs.event("staff_audit", actor_role=who.role, subject_id=subject_id, reason=action)
