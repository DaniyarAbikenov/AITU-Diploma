"""The administrator's CRM view: the dashboard (people, being online, sign-ins, loaded operations), anomalies, the saved
context of failed operations, and soft deletion of people. Admin only; reads only counts and ids, never money or texts."""
import re
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.errors import ApiError
from app.core.roles import ADMIN, audit, require
from app.core.security import revoke_sessions
from app.models import AuditLog, ErrorLog, ImportBatch, ProblemCapture, SupportThread, Transaction, User
from app.schemas import InModel, Ok
from app.services import problems

router = APIRouter(tags=["admin"])
TZ = ZoneInfo("Asia/Almaty")
ONLINE = timedelta(minutes=10)  # last_seen_at is refreshed at most every 5 minutes
ACTIVE = timedelta(minutes=30)  # did something that is written to the journal
DAYS = 14


def _iso(d: datetime | None) -> str | None:
    return d and (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).isoformat()


def _aware(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


class DayPoint(BaseModel):
    day: str
    value: int


class SourceRow(BaseModel):
    source: str | None  # None: came without a labelled link
    people: int
    withData: int  # of them, how many have at least one operation


class DashboardOut(BaseModel):
    at: str
    users: dict  # total, active, blocked, deleted, withData
    newUsers: dict  # today, week, month
    online: int
    activeNow: int
    dau: int
    wau: int
    mau: int
    logins24h: int
    logouts24h: int
    failedLogins24h: int
    operations: dict  # total, loaded24h, loaded7d
    imports: dict  # done7d, failed7d, needReview7d
    support: dict  # waiting, chatting, total7d
    problems: dict  # open, withFile
    errors24h: int
    signups: list[DayPoint]
    sources: list[SourceRow]  # sign-ups of the last 30 days by the label of the link
    logins: list[DayPoint]
    loaded: list[DayPoint]
    hourly: list[DayPoint]  # sign-ins by hour of the last 24 hours (Almaty time)


def _by_day(rows: list[tuple[datetime, int]], days: list[date]) -> list[DayPoint]:
    got: dict[date, int] = {}
    for at, n in rows:
        d = _aware(at).astimezone(TZ).date()
        got[d] = got.get(d, 0) + n
    return [DayPoint(day=d.isoformat(), value=got.get(d, 0)) for d in days]


@router.get("/admin/dashboard", response_model=DashboardOut)
def dashboard(_: User = Depends(require(ADMIN)), db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    today = now.astimezone(TZ).date()
    days = [today - timedelta(days=i) for i in range(DAYS - 1, -1, -1)]
    since = datetime.combine(days[0], datetime.min.time(), TZ).astimezone(timezone.utc)

    def count(*where) -> int:
        return db.scalar(select(func.count()).select_from(User).where(*where)) or 0

    def distinct_actors(delta: timedelta) -> int:
        return db.scalar(select(func.count(func.distinct(AuditLog.actor_id))).where(
            AuditLog.at >= now - delta, AuditLog.actor_id.is_not(None), AuditLog.actor_role != "anonymous")) or 0

    def audits(action: str, delta: timedelta) -> int:
        return db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.action == action, AuditLog.at >= now - delta)) or 0

    alive = User.deleted_at.is_(None)
    users = {"total": count(alive), "active": count(alive, User.is_active.is_(True)),
             "blocked": count(alive, User.is_active.is_(False)), "deleted": count(User.deleted_at.is_not(None)),
             "withData": db.scalar(select(func.count(func.distinct(Transaction.user_id)))) or 0}
    day_start = datetime.combine(today, datetime.min.time(), TZ).astimezone(timezone.utc)
    new = {"today": count(User.created_at >= day_start), "week": count(User.created_at >= now - timedelta(days=7)),
           "month": count(User.created_at >= now - timedelta(days=30))}

    has_ops = select(Transaction.id).where(Transaction.user_id == User.id).exists()
    sources = [SourceRow(source=s, people=n, withData=m or 0) for s, n, m in db.execute(
        select(User.came_from, func.count(), func.sum(case((has_ops, 1), else_=0)))
        .where(alive, User.role == "user", User.created_at >= now - timedelta(days=30))
        .group_by(User.came_from).order_by(func.count().desc(), User.came_from))]
    signups = [(at, 1) for (at,) in db.execute(select(User.created_at).where(User.created_at >= since))]
    sign_rows = list(db.execute(select(AuditLog.at).where(AuditLog.action == "login", AuditLog.at >= since)))
    logins = [(at, 1) for (at,) in sign_rows]
    loads = [(at, n or 0) for at, n in db.execute(select(ImportBatch.created_at, ImportBatch.parsed).where(ImportBatch.created_at >= since))]
    hours_from = (now - timedelta(hours=23)).replace(minute=0, second=0, microsecond=0)
    hour_rows = [at for (at,) in db.execute(select(AuditLog.at).where(AuditLog.action == "login", AuditLog.at >= hours_from))]
    hourly = []
    for i in range(24):
        a = hours_from + timedelta(hours=i)
        hourly.append(DayPoint(day=a.astimezone(TZ).strftime("%H:00"),
                               value=sum(1 for at in hour_rows if a <= _aware(at) < a + timedelta(hours=1))))
    week = now - timedelta(days=7)
    imp = {"done7d": db.scalar(select(func.count()).select_from(ImportBatch).where(ImportBatch.created_at >= week, ImportBatch.source == "pdf")) or 0,
           "failed7d": audits("import_failed", timedelta(days=7)),
           "needReview7d": db.scalar(select(func.coalesce(func.sum(ImportBatch.needs_review), 0)).where(ImportBatch.created_at >= week)) or 0}
    ops = {"total": db.scalar(select(func.count()).select_from(Transaction)) or 0,
           "loaded24h": db.scalar(select(func.coalesce(func.sum(ImportBatch.parsed), 0)).where(ImportBatch.created_at >= now - timedelta(days=1))) or 0,
           "loaded7d": db.scalar(select(func.coalesce(func.sum(ImportBatch.parsed), 0)).where(ImportBatch.created_at >= week)) or 0}
    sup = {"waiting": db.scalar(select(func.count()).select_from(SupportThread).where(SupportThread.status == "open")) or 0,
           "chatting": db.scalar(select(func.count()).select_from(SupportThread).where(SupportThread.status.in_(("chatting", "awaiting_email")))) or 0,
           "total7d": db.scalar(select(func.count()).select_from(SupportThread).where(SupportThread.created_at >= week)) or 0}
    prob = {"open": db.scalar(select(func.count()).select_from(ProblemCapture).where(ProblemCapture.resolved_at.is_(None))) or 0,
            "withFile": db.scalar(select(func.count()).select_from(ProblemCapture).where(ProblemCapture.blob.is_not(None))) or 0}
    return DashboardOut(
        at=now.isoformat(), users=users, newUsers=new,
        online=count(alive, User.last_seen_at >= now - ONLINE), activeNow=distinct_actors(ACTIVE),
        dau=distinct_actors(timedelta(days=1)), wau=distinct_actors(timedelta(days=7)), mau=distinct_actors(timedelta(days=30)),
        logins24h=audits("login", timedelta(days=1)), logouts24h=audits("logout", timedelta(days=1)),
        failedLogins24h=audits("login_failed", timedelta(days=1)), operations=ops, imports=imp, support=sup, problems=prob,
        errors24h=db.scalar(select(func.count()).select_from(ErrorLog).where(ErrorLog.level == "error", ErrorLog.at >= now - timedelta(days=1))) or 0,
        signups=_by_day(signups, days), sources=sources, logins=_by_day(logins, days), loaded=_by_day(loads, days), hourly=hourly)


# ---- anomalies
class AnomalyOut(BaseModel):
    kind: str
    severity: str  # info | warn | high
    userId: int | None
    email: str | None
    count: int
    lastAt: str | None


STAFF_ACTIONS = {"impersonate": "impersonation", "change_role": "role_changed", "block_user": "user_blocked",
                 "soft_delete_user": "user_deleted", "erase_user_data": "data_erased", "force_logout": "forced_logout"}
SPIKE_ERRORS = 20  # server errors in one hour


@router.get("/admin/anomalies", response_model=list[AnomalyOut])
def anomalies(_: User = Depends(require(ADMIN)), db: Session = Depends(get_db)):
    """Unusual things of the last 24 hours, computed from the journals. The older alerts stay in the monitor."""
    now = datetime.now(timezone.utc)
    since = now - timedelta(hours=24)
    out: list[tuple] = []
    # many different accounts failed to sign in within an hour: guessing across accounts
    hour = db.execute(select(func.count(func.distinct(AuditLog.subject_id)), func.max(AuditLog.at))
                      .where(AuditLog.action == "login_failed", AuditLog.at >= now - timedelta(hours=1))).one()
    if (hour[0] or 0) >= 10:
        out.append(("login_spread", "high", None, hour[0], hour[1]))
    errs = db.execute(select(func.count(), func.max(ErrorLog.at)).where(ErrorLog.level == "error", ErrorLog.at >= now - timedelta(hours=1))).one()
    if (errs[0] or 0) >= SPIKE_ERRORS:
        out.append(("error_spike", "high", None, errs[0], errs[1]))
    for action, kind in STAFF_ACTIONS.items():
        for who, n, at in db.execute(select(AuditLog.subject_id, func.count(), func.max(AuditLog.at))
                                     .where(AuditLog.action == action, AuditLog.at >= since).group_by(AuditLog.subject_id)):
            out.append((kind, "high" if kind in ("data_erased", "impersonation") else "warn", who, n, at))
    for who, n, at in db.execute(select(ProblemCapture.user_id, func.count(), func.max(ProblemCapture.at))
                                 .where(ProblemCapture.at >= since, ProblemCapture.resolved_at.is_(None)).group_by(ProblemCapture.user_id)):
        out.append(("problem_saved", "warn", who, n, at))
    waiting = db.execute(select(func.count(), func.max(SupportThread.updated_at)).where(SupportThread.status == "open")).one()
    if waiting[0]:
        out.append(("support_waiting", "info", None, waiting[0], waiting[1]))
    ids = {o[2] for o in out if o[2]}
    emails = dict(db.execute(select(User.id, User.email).where(User.id.in_(ids))).all()) if ids else {}
    order = {"high": 0, "warn": 1, "info": 2}
    return [AnomalyOut(kind=k, severity=sv, userId=u, email=emails.get(u), count=n, lastAt=_iso(at))
            for k, sv, u, n, at in sorted(out, key=lambda o: (order[o[1]], -(_aware(o[4]).timestamp() if o[4] else 0)))]


# ---- failed operations with their context
class ProblemOut(BaseModel):
    id: int
    at: str
    userId: int | None
    email: str | None
    kind: str
    status: int | None
    reason: str | None
    bank: str | None
    requestId: str | None
    fileName: str | None
    fileSize: int | None
    fileSha256: str | None
    hasFile: bool
    purged: bool
    context: dict | None
    note: str | None
    resolved: bool


class ProblemPatch(InModel):
    note: str | None = None
    resolved: bool | None = None


def _problem(r: ProblemCapture, email: str | None) -> ProblemOut:
    return ProblemOut(id=r.id, at=_iso(r.at), userId=r.user_id, email=email, kind=r.kind, status=r.status, reason=r.reason, bank=r.bank,
                      requestId=r.request_id, fileName=r.file_name, fileSize=r.file_size, fileSha256=r.file_sha256,
                      hasFile=r.blob is not None, purged=r.purged_at is not None, context=r.context, note=r.note,
                      resolved=r.resolved_at is not None)


def _get(db: Session, pid: int) -> ProblemCapture:
    r = db.get(ProblemCapture, pid) if 0 < pid < 2**31 else None
    if r is None:
        raise ApiError(404, "Запись не найдена")
    return r


@router.get("/admin/problems", response_model=list[ProblemOut])
def list_problems(resolved: bool = False, limit: int = Query(default=100, ge=1, le=300), _: User = Depends(require(ADMIN)),
                  db: Session = Depends(get_db)):
    stmt = select(ProblemCapture).order_by(ProblemCapture.id.desc()).limit(limit)
    stmt = stmt.where(ProblemCapture.resolved_at.is_not(None) if resolved else ProblemCapture.resolved_at.is_(None))
    rows = list(db.scalars(stmt))
    ids = {r.user_id for r in rows if r.user_id}
    emails = dict(db.execute(select(User.id, User.email).where(User.id.in_(ids))).all()) if ids else {}
    return [_problem(r, emails.get(r.user_id)) for r in rows]


@router.patch("/admin/problems/{pid}", response_model=ProblemOut)
def patch_problem(pid: int, body: ProblemPatch, who: User = Depends(require(ADMIN)), db: Session = Depends(get_db)):
    r = _get(db, pid)
    if body.note is not None:
        r.note = body.note.strip()[:1000] or None
    if body.resolved is not None:
        r.resolved_at = datetime.now(timezone.utc) if body.resolved else None
    audit(db, who, "problem_resolved" if body.resolved else "problem_note", r.user_id, f"problem={r.id}")
    db.commit()
    email = db.scalar(select(User.email).where(User.id == r.user_id)) if r.user_id else None
    return _problem(r, email)


@router.get("/admin/problems/{pid}/file")
def problem_file(pid: int, who: User = Depends(require(ADMIN)), db: Session = Depends(get_db)):
    """The uploaded file of a failed import. Opening it is written to the journal."""
    r = _get(db, pid)
    if r.blob is None:
        raise ApiError(404, "Файл уже удалён")
    try:
        data = problems.unseal(r.blob)
    except Exception:
        raise ApiError(500, "Файл не удалось расшифровать: ключ изменился") from None
    audit(db, who, "download_problem_file", r.user_id, f"problem={r.id}")
    db.commit()
    name = re.sub(r"[^A-Za-z0-9._-]", "_", r.file_name or f"problem-{r.id}.pdf")
    return Response(content=data, media_type="application/octet-stream",
                    headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"})


# ---- soft deletion of people
@router.post("/admin/users/{user_id}/delete", response_model=Ok)
def soft_delete_user(user_id: int, who: User = Depends(require(ADMIN)), db: Session = Depends(get_db)):
    """The person disappears from the lists and cannot sign in; the data stays and the administrator can restore them.
    Erasing the data for good is a separate step (`/erase`)."""
    u = db.get(User, user_id) if 0 < user_id < 2**31 else None
    if u is None:
        raise ApiError(404, "Пользователь не найден")
    if u.id == who.id or u.role == ADMIN:
        raise ApiError(403, "Администратора так не удалить: сначала смените роль")
    if u.deleted_at is not None:
        raise ApiError(409, "Пользователь уже удалён")
    audit(db, who, "soft_delete_user", u.id)
    u.deleted_at, u.is_active = datetime.now(timezone.utc), False
    revoke_sessions(db, u.id)
    db.commit()
    return Ok()


@router.post("/admin/users/{user_id}/restore", response_model=Ok)
def restore_user(user_id: int, who: User = Depends(require(ADMIN)), db: Session = Depends(get_db)):
    u = db.get(User, user_id) if 0 < user_id < 2**31 else None
    if u is None or u.deleted_at is None:
        raise ApiError(404, "Удалённый пользователь не найден")
    audit(db, who, "restore_user", u.id)
    u.deleted_at, u.is_active = None, True
    db.commit()
    return Ok()
