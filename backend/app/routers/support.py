"""The support chat: the widget in the corner (any visitor) and the conversations in the admin."""
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.errors import ApiError
from app.core.ratelimit import client_ip, hit
from app.core.roles import ADMIN, audit, require
from app.core.security import SESSION_COOKIE, check_origin, session_of
from app.models import SupportMessage, SupportThread, User
from app.schemas import InModel, Ok
from app.services import support

router = APIRouter(tags=["support"])


# ---- the widget
class SuggestionOut(BaseModel):
    key: str
    title: str


class SupportMessageOut(BaseModel):
    id: int
    role: str  # user | bot | staff
    text: str
    at: str


class SupportStateOut(BaseModel):
    token: str
    status: str
    messages: list[SupportMessageOut]
    suggestions: list[SuggestionOut]
    askEmail: bool
    emailGuess: str | None = None
    canFinish: bool = False
    sent: bool = False
    followUp: bool = False


class SupportSayIn(InModel):
    token: str | None = Field(default=None, max_length=64)
    text: str | None = Field(default=None, max_length=support.MAX_TEXT)
    action: str | None = Field(default=None, pattern="^(other|helped|not_helped|done)$")
    faq: str | None = Field(default=None, max_length=40)
    page: str | None = Field(default=None, max_length=200)


def _signed_in(db: Session, request: Request, authorization: str | None) -> User | None:
    bearer = authorization[7:] if authorization and authorization.lower().startswith("bearer ") else None
    row = session_of(db, bearer or request.cookies.get(SESSION_COOKIE))
    user = db.get(User, row.user_id) if row else None
    return user if user is not None and user.is_active and not row.impersonator_id else None


def _state(db: Session, t: SupportThread, token: str, extra: dict | None = None) -> SupportStateOut:
    extra = extra or {}
    return SupportStateOut(token=token, status=t.status, messages=support.public_messages(db, t),
                           suggestions=extra.get("suggestions", []), askEmail=bool(extra.get("askEmail") or t.status == "awaiting_email"),
                           emailGuess=extra.get("emailGuess"), canFinish=bool(extra.get("canFinish")),
                           sent=bool(extra.get("sent")), followUp=bool(extra.get("followUp")))


@router.get("/support/faq", response_model=list[SuggestionOut])
def faq():
    return support.faq_list()


@router.get("/support/thread", response_model=SupportStateOut)
def thread(token: str = Query(max_length=64), db: Session = Depends(get_db)):
    """The conversation again after a reload (the browser keeps the token)."""
    t = support.get_thread(db, token)
    return _state(db, t, token)


@router.post("/support/say", response_model=SupportStateOut)
def say(body: SupportSayIn, request: Request, authorization: Annotated[str | None, Header()] = None, db: Session = Depends(get_db)):
    """One message or one button press. Without a token a new conversation starts. No sign-in is needed: people who
    cannot sign in write here too, so it is limited per address and per hour."""
    check_origin(request)
    hit(db, [(60, ("support", client_ip(request))), (2000, ("support-all",))])
    user = _signed_in(db, request, authorization)
    if body.token:
        t, token = support.get_thread(db, body.token), body.token
        if t.user_id and (user is None or user.id != t.user_id):
            raise ApiError(404, "Разговор не найден")
    else:
        t, token = support.start_thread(db, user, body.page)
    if not (body.text or body.action or body.faq):
        if body.token:
            return _state(db, t, token)
        support.add(db, t, "bot", "Здравствуйте, опишите, что случилось.")
        db.commit()
        return _state(db, t, token, {"suggestions": [{"key": k["key"], "title": k["title"]} for k in support.faq_list()]})
    was = t.status
    extra = support.handle(db, t, user, body.text, body.action, body.faq)
    if extra.get("sent") and was != "open":
        support.notify_staff(db, t)
    db.commit()
    return _state(db, t, token, extra)


# ---- the admin
class SupportRowOut(BaseModel):
    id: int
    status: str
    email: str | None
    userId: int | None
    userEmail: str | None
    page: str | None
    createdAt: str
    updatedAt: str
    unread: int
    messages: int
    preview: str


class SupportDetailOut(BaseModel):
    thread: SupportRowOut
    messages: list[SupportMessageOut]


class SupportReplyIn(InModel):
    text: str = Field(min_length=1, max_length=support.MAX_TEXT)


class SupportStatusIn(InModel):
    status: str = Field(pattern="^(closed|open)$")


def _row(db: Session, t: SupportThread, counts: dict, first: dict, emails: dict) -> SupportRowOut:
    return SupportRowOut(id=t.id, status=t.status, email=t.email, userId=t.user_id, userEmail=emails.get(t.user_id), page=t.page,
                         createdAt=t.created_at.isoformat(), updatedAt=t.updated_at.isoformat(), unread=t.staff_unread,
                         messages=counts.get(t.id, 0), preview=(first.get(t.id) or "")[:140])


def _rows(db: Session, threads: list[SupportThread]) -> list[SupportRowOut]:
    ids = [t.id for t in threads]
    counts = dict(db.execute(select(SupportMessage.thread_id, func.count()).where(SupportMessage.thread_id.in_(ids))
                             .group_by(SupportMessage.thread_id)).all()) if ids else {}
    first: dict[int, str] = {}
    if ids:
        for m in db.scalars(select(SupportMessage).where(SupportMessage.thread_id.in_(ids), SupportMessage.role == "user")
                            .order_by(SupportMessage.id)):
            first.setdefault(m.thread_id, m.text)
    uids = {t.user_id for t in threads if t.user_id}
    emails = dict(db.execute(select(User.id, User.email).where(User.id.in_(uids))).all()) if uids else {}
    return [_row(db, t, counts, first, emails) for t in threads]


@router.get("/admin/support", response_model=list[SupportRowOut])
def admin_threads(status: str | None = Query(default=None, pattern="^(chatting|awaiting_email|open|answered|solved|closed|waiting)$"),
                  limit: int = Query(default=100, ge=1, le=300), _: User = Depends(require(ADMIN)), db: Session = Depends(get_db)):
    """`waiting` = what needs a human: an e-mail was left and nobody has answered yet."""
    stmt = select(SupportThread).order_by(SupportThread.updated_at.desc()).limit(limit)
    if status == "waiting":
        stmt = stmt.where(SupportThread.status == "open")
    elif status:
        stmt = stmt.where(SupportThread.status == status)
    return _rows(db, list(db.scalars(stmt)))


@router.get("/admin/support/{thread_id}", response_model=SupportDetailOut)
def admin_thread(thread_id: int, who: User = Depends(require(ADMIN)), db: Session = Depends(get_db)):
    t = db.get(SupportThread, thread_id) if 0 < thread_id < 2**31 else None
    if t is None:
        raise ApiError(404, "Обращение не найдено")
    audit(db, who, "read_support", t.user_id, f"thread={t.id}")
    t.staff_unread = 0
    db.commit()
    return SupportDetailOut(thread=_rows(db, [t])[0], messages=support.public_messages(db, t))


def _thread(db: Session, thread_id: int) -> SupportThread:
    t = db.get(SupportThread, thread_id) if 0 < thread_id < 2**31 else None
    if t is None:
        raise ApiError(404, "Обращение не найдено")
    return t


@router.post("/admin/support/{thread_id}/reply", response_model=SupportDetailOut)
def admin_reply(thread_id: int, body: SupportReplyIn, who: User = Depends(require(ADMIN)), db: Session = Depends(get_db)):
    t = _thread(db, thread_id)
    support.reply(db, t, who, body.text)
    audit(db, who, "support_reply", t.user_id, f"thread={t.id}")
    db.commit()
    return SupportDetailOut(thread=_rows(db, [t])[0], messages=support.public_messages(db, t))


@router.patch("/admin/support/{thread_id}", response_model=Ok)
def admin_status(thread_id: int, body: SupportStatusIn, who: User = Depends(require(ADMIN)), db: Session = Depends(get_db)):
    from app.models.base import utcnow

    t = _thread(db, thread_id)
    t.status = body.status if body.status == "closed" or not t.email else "open"
    t.closed_at = utcnow() if body.status == "closed" else None
    audit(db, who, f"support_{body.status}", t.user_id, f"thread={t.id}")
    db.commit()
    return Ok()
