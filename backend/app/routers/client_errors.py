"""Errors of the browser come here and the server passes them on, so the page talks to no third party, the person's IP
address is not sent to one and the DSN stays on the server. Only a type name and code positions are accepted."""
from typing import Annotated

import sentry_sdk
from fastapi import APIRouter, Depends, Header, Request, Response
from pydantic import Field
from sqlalchemy.orm import Session

from app.core import errorlog
from app.core.db import get_db
from app.core.ratelimit import client_ip, hit
from app.core.security import SESSION_COOKIE, session_of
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


def _user_id(db: Session, request: Request, authorization: str | None) -> int | None:
    bearer = authorization[7:] if authorization and authorization.lower().startswith("bearer ") else None
    row = session_of(db, bearer or request.cookies.get(SESSION_COOKIE))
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
    uid = _user_id(db, request, authorization)
    if uid:
        event["user"] = {"id": str(uid)}
    sentry_sdk.capture_event(event)  # does nothing without SENTRY_DSN
    # the administrator's own log: the same few facts, nothing the page could add in free text
    where = "; ".join(f"{f.filename}:{f.lineno}:{f.colno} {f.function}" for f in body.frames[:30])
    errorlog.record({"state": {"request_id": getattr(request.state, "request_id", None), "actor": {"id": uid, "role": None} if uid else {}},
                     "path": body.page, "method": "GET"}, None, 500, source="frontend", error_type=body.name,
                    message=f"страница {body.page}", stack=where or None)
    return Response(status_code=204)
