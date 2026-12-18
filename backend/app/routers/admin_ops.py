"""Administrator: the error log and the mail. Read and managed by admins only (operators see neither: they hold
tracebacks and the settings of the mail)."""
from datetime import date, datetime, time, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core import errorlog
from app.core.db import get_db
from app.core.errors import ApiError
from app.core.roles import ADMIN, audit, require
from app.models import EmailOutbox, ErrorLog, User
from app.schemas import InModel, Ok
from app.services import mail, sysvars

router = APIRouter(tags=["admin"])


def _iso(d: datetime | None) -> str | None:
    return None if d is None else (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).isoformat()


# ---- the error log
class ErrorOut(BaseModel):
    id: int
    at: str
    requestId: str | None
    source: str
    level: str
    status: int | None
    type: str
    message: str | None
    route: str | None
    method: str | None
    actorId: int | None
    actorEmail: str | None
    actorRole: str | None
    impersonatorId: int | None
    fingerprint: str


class ErrorDetailOut(ErrorOut):
    path: str | None
    query: str | None
    stack: str | None
    context: dict | None
    sameCount: int  # how many times this failure was written (the same type, place and endpoint)


class ErrorGroupOut(BaseModel):
    fingerprint: str
    type: str
    route: str | None
    status: int | None
    count: int
    users: int
    firstAt: str
    lastAt: str
    lastId: int


def _emails(db: Session, ids) -> dict[int, str]:
    ids = {i for i in ids if i}
    return {i: e for i, e in db.execute(select(User.id, User.email).where(User.id.in_(ids))).all()} if ids else {}


def _out(r: ErrorLog, emails: dict[int, str]) -> dict:
    return dict(id=r.id, at=_iso(r.at), requestId=r.request_id, source=r.source, level=r.level, status=r.status,
                type=r.error_type, message=r.message, route=r.route, method=r.method, actorId=r.actor_id,
                actorEmail=emails.get(r.actor_id), actorRole=r.actor_role, impersonatorId=r.impersonator_id,
                fingerprint=r.fingerprint)


def error_filter(level: str | None = Query(default=None, pattern="^(error|warn)$"), status: int | None = Query(default=None, ge=100, le=599),
                 source: str | None = Query(default=None, pattern="^(backend|frontend|mail)$"),
                 route: str | None = Query(default=None, max_length=100), type: str | None = Query(default=None, max_length=100),
                 user: int | None = None, request_id: str | None = Query(default=None, max_length=32),
                 fingerprint: str | None = Query(default=None, max_length=40), q: str | None = Query(default=None, max_length=100),
                 date_from: date | None = None, date_to: date | None = None):
    stmt = select(ErrorLog)
    if level:
        stmt = stmt.where(ErrorLog.level == level)
    if status:
        stmt = stmt.where(ErrorLog.status == status)
    if source:
        stmt = stmt.where(ErrorLog.source == source)
    if route:
        stmt = stmt.where(ErrorLog.route.contains(route, autoescape=True))
    if type:
        stmt = stmt.where(ErrorLog.error_type == type)
    if user is not None:
        stmt = stmt.where((ErrorLog.actor_id == user) | (ErrorLog.impersonator_id == user))
    if request_id:
        stmt = stmt.where(ErrorLog.request_id == request_id.strip())
    if fingerprint:
        stmt = stmt.where(ErrorLog.fingerprint == fingerprint)
    if q:
        stmt = stmt.where(or_(ErrorLog.message.icontains(q, autoescape=True), ErrorLog.route.icontains(q, autoescape=True),
                              ErrorLog.error_type.icontains(q, autoescape=True), ErrorLog.stack.icontains(q, autoescape=True)))
    if date_from and 1900 < date_from.year < 9000:
        stmt = stmt.where(ErrorLog.at >= datetime.combine(date_from, time(), timezone.utc))
    if date_to and 1900 < date_to.year < 9000:
        stmt = stmt.where(ErrorLog.at < datetime.combine(date_to + timedelta(days=1), time(), timezone.utc))
    return stmt


@router.get("/admin/errors", response_model=list[ErrorOut])
def errors(stmt=Depends(error_filter), limit: int = Query(default=100, ge=1, le=500), offset: int = Query(default=0, ge=0, le=10**7),
           _: object = Depends(require(ADMIN)), db: Session = Depends(get_db)):
    rows = db.scalars(stmt.order_by(ErrorLog.id.desc()).limit(limit).offset(offset)).all()
    emails = _emails(db, (r.actor_id for r in rows))
    return [_out(r, emails) for r in rows]


@router.get("/admin/errors/groups", response_model=list[ErrorGroupOut])
def error_groups(days: int = Query(default=7, ge=1, le=365), _: object = Depends(require(ADMIN)), db: Session = Depends(get_db)):
    """The same failure in the same place is one line: how often, to how many people, when first and last."""
    since = datetime.now(timezone.utc) - timedelta(days=days)
    rows = db.execute(
        select(ErrorLog.fingerprint, func.max(ErrorLog.error_type), func.max(ErrorLog.route), func.max(ErrorLog.status),
               func.count(ErrorLog.id), func.count(func.distinct(ErrorLog.actor_id)), func.min(ErrorLog.at),
               func.max(ErrorLog.at), func.max(ErrorLog.id))
        .where(ErrorLog.at >= since, ErrorLog.level == "error").group_by(ErrorLog.fingerprint)
        .order_by(func.max(ErrorLog.id).desc()).limit(100)).all()
    return [ErrorGroupOut(fingerprint=f, type=t, route=r, status=s, count=n, users=u, firstAt=_iso(a), lastAt=_iso(b), lastId=i)
            for f, t, r, s, n, u, a, b, i in rows]


@router.get("/admin/errors/{error_id}", response_model=ErrorDetailOut)
def error_detail(error_id: int, _: object = Depends(require(ADMIN)), db: Session = Depends(get_db)):
    r = db.get(ErrorLog, error_id)
    if r is None:
        raise ApiError(404, "Запись не найдена")
    same = db.scalar(select(func.count(ErrorLog.id)).where(ErrorLog.fingerprint == r.fingerprint)) or 0
    return ErrorDetailOut(**_out(r, _emails(db, [r.actor_id])), path=r.path, query=r.query, stack=r.stack, context=r.context,
                          sameCount=same)


class ErrorPrune(InModel):
    olderThanDays: int = Field(ge=0, le=3650)


@router.post("/admin/errors/prune", response_model=Ok)
def error_prune(body: ErrorPrune, who=Depends(require(ADMIN)), db: Session = Depends(get_db)):
    n = errorlog.prune(db, body.olderThanDays)
    audit(db, who, "errors_prune", detail=f"older_than_days={body.olderThanDays} removed={n}")
    db.commit()
    return Ok()


# ---- mail
class MailStatusOut(BaseModel):
    configured: bool
    enabled: bool
    switch: bool
    problems: list[str]
    host: str | None
    port: int | None
    security: str
    sender: str | None
    login: bool
    queue: dict[str, int]


class MailSwitchIn(InModel):
    enabled: bool


class MailTestIn(InModel):
    to: str = Field(max_length=254)
    lang: str = Field(default="ru", pattern="^(ru|en|kk)$")


class OutboxOut(BaseModel):
    id: int
    createdAt: str
    to: str
    template: str
    status: str
    attempts: int
    sentAt: str | None
    error: str | None


@router.get("/admin/mail", response_model=MailStatusOut)
def mail_status(_: object = Depends(require(ADMIN)), db: Session = Depends(get_db)):
    return mail.status(db)


@router.put("/admin/mail", response_model=MailStatusOut)
def mail_switch(body: MailSwitchIn, who=Depends(require(ADMIN)), db: Session = Depends(get_db)):
    if body.enabled and not mail.configured():
        raise ApiError(409, "Почту нельзя включить: " + "; ".join(mail.problems()))
    sysvars.put(db, "mail.enabled", body.enabled, who.id, category="other",
                title_ru="Отправлять письма (нужны SMTP-данные на сервере)")
    audit(db, who, "mail_switch", detail="on" if body.enabled else "off")
    db.commit()
    return mail.status(db)


@router.post("/admin/mail/test", response_model=Ok)
def mail_test(body: MailTestIn, who=Depends(require(ADMIN)), db: Session = Depends(get_db)):
    """One letter straight to the mail server, so the data is checked before the switch is turned on."""
    try:
        mail.send_test(body.to, body.lang)
    except mail.MailError as exc:
        audit(db, who, "mail_test", detail="failed")
        db.commit()
        raise ApiError(502, f"Письмо не ушло: {exc}", code="mail") from None
    audit(db, who, "mail_test", detail="sent")
    db.commit()
    return Ok()


@router.get("/admin/mail/outbox", response_model=list[OutboxOut])
def mail_outbox(limit: int = Query(default=50, ge=1, le=200), _: object = Depends(require(ADMIN)), db: Session = Depends(get_db)):
    rows = db.scalars(select(EmailOutbox).order_by(EmailOutbox.id.desc()).limit(limit)).all()
    return [OutboxOut(id=r.id, createdAt=_iso(r.created_at), to=r.to_email, template=r.template, status=r.status,
                      attempts=r.attempts, sentAt=_iso(r.sent_at), error=r.error) for r in rows]
