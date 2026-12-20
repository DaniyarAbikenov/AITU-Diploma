"""Helpers of the routers: dependencies that need a service, and the description of plain answers."""
from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.errors import ApiError
from app.core.security import principal
from app.features import BY_KEY
from app.models import User
from app.services.features import OFF_TEXT, allowed


def gate(key: str):
    """Dependency: refuses the request while the function is closed for the person who signed in."""
    BY_KEY[key]  # a typo fails at start, not at the first request

    def dep(who: User = Depends(principal), db: Session = Depends(get_db)) -> None:
        if not allowed(db, who, key):
            raise ApiError(403, OFF_TEXT, code="feature_off")
    return dep


def documented(model) -> dict:
    """`responses=` of an endpoint that returns a ready dict: the contract gets the model, the answer goes out as it is
    (no second validation of a large answer, no field dropped)."""
    return {200: {"model": model}}
