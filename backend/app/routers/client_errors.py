"""Errors of the browser come here and the server passes them on, so the page talks to no third party, the person's IP
address is not sent to one and the DSN stays on the server. Only a type name and code positions are accepted."""
from typing import Annotated

import jwt
import sentry_sdk
from fastapi import APIRouter, Depends, Header, Request, Response
from pydantic import Field
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db
from app.core.ratelimit import client_ip, hit
from app.models import AuthSession
from app.schemas import InModel

router = APIRouter(tags=["ops"])


class Frame(InModel):
    filename: str = Field(max_length=120, pattern=r"^[A-Za-z0-9_./\-]+$")
    function: str = Field(default="?", max_length=80, pattern=r"^[A-Za-z0-9_.$<> \[\]?]*$")
    lineno: int = Field(ge=0, le=10_000_000)
    colno: int = Field(ge=0, le=10_000_000)


class ClientErrorIn(InModel):
    name: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_]{0,59}$")
    page: str = Field(max_length=80, pattern=r"^/[a-z\-/]*$")
    frames: list[Frame] = Field(default_factory=list, max_length=30)


def _user_id(db: Session, authorization: str | None) -> int | None:
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    try:
        payload = jwt.decode(authorization[7:], settings.jwt_secret, algorithms=["HS256"])
        row = db.get(AuthSession, str(payload.get("jti")))
    except jwt.PyJWTError:
        return None
    return row.user_id if row else None


@router.post("/client-errors", status_code=204)
def client_error(body: ClientErrorIn, request: Request, authorization: Annotated[str | None, Header()] = None,
                 db: Session = Depends(get_db)):
    """No sign-in needed (the sign-in page can break too), so it is limited per address and in total: the free plan
    counts every event."""
    hit(db, [(20, ("client-error", client_ip(request))), (100, ("client-error-all",))])
    frames = [{**f.model_dump(), "in_app": True} for f in body.frames]
    event = {
        "platform": "javascript", "level": "error", "tags": {"source": "frontend", "page": body.page},
        "exception": {"values": [{"type": body.name, "stacktrace": {"frames": frames}}]},
    }
    if uid := _user_id(db, authorization):
        event["user"] = {"id": str(uid)}
    sentry_sdk.capture_event(event)  # does nothing without SENTRY_DSN
    return Response(status_code=204)
