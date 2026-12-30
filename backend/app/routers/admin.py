"""Staff and system endpoints. Operators read, admins manage. Every change is written to the audit log."""
import csv
import io
import json
import os
import secrets
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, File, Query, Request, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import passwords
from app.core.config import demo_account_off, settings
from app.core.db import get_db
from app.core.errors import ApiError
from app.core.roles import ADMIN, OPERATOR, ROLES, audit, require
from app.core.security import (
    BACK_COOKIE,
    IMPERSONATION_TTL,
    _aware,
    hash_password,
    principal,
    queue_cookie,
    revoke_sessions,
    session_of,
    sign_in,
)
from app.features import PREFIX as FEATURE_PREFIX
from app.models import (
    Account,
    AuditLog,
    AuthSession,
    CityPrice,
    FxRate,
    ImportBatch,
    MacroSeries,
    ScenarioEntry,
    SystemVariable,
    SystemVariableVersion,
    Transaction,
    User,
)
from app.schemas import AuthOut, InModel, Ok
from app.services import (
    gap_radar,
    identities,
    key_rate,
    limit_inputs,
    macro_feed,
    nudges,
    price_stats,
    profile,
    spend_strategy,
    sysvars,
)
from app.services import scenario_reference as scn

router = APIRouter(tags=["admin"])
MAX_SCENARIO_FILE = 2 * 1024 * 1024  # the general limit of a request body is 256 KB; this route has its own (middleware)


# ---- users and roles
class StaffUserOut(BaseModel):
    id: int
    email: str
    name: str
    role: str
    isActive: bool
    createdAt: str
    consentAt: str | None
    lastSeenAt: str | None = None
    operations: int = 0
    deletedAt: str | None = None


class UserPatch(InModel):
    role: str | None = None
    isActive: bool | None = None


def _iso(d: datetime | None) -> str | None:
    """SQLite returns naive datetimes; they are UTC."""
    return d and (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).isoformat()


def _staff_user(u: User, operations: int = 0) -> StaffUserOut:
    return StaffUserOut(id=u.id, email=u.email, name=u.name, role=u.role, isActive=u.is_active,
                        createdAt=_iso(u.created_at), consentAt=_iso(u.consent_at), lastSeenAt=_iso(u.last_seen_at),
                        operations=operations, deletedAt=_iso(u.deleted_at))


def _operations(db: Session, user_id: int | None = None) -> dict[int, int]:
    stmt = select(Transaction.user_id, func.count()).group_by(Transaction.user_id)
    if user_id is not None:
        stmt = stmt.where(Transaction.user_id == user_id)
    return dict(db.execute(stmt).all())


def _user(db: Session, user_id: int) -> User:
    u = db.get(User, user_id) if 0 < user_id < 2**31 else None
    if u is None:
        raise ApiError(404, "Пользователь не найден")
    return u


@router.get("/admin/users", response_model=list[StaffUserOut])
def list_users(q: str | None = Query(default=None, max_length=100), role: str | None = None, deleted: bool = False,
               who: User = Depends(require(ADMIN, OPERATOR)), db: Session = Depends(get_db)):
    stmt = select(User).order_by(User.id)
    stmt = stmt.where(User.deleted_at.is_not(None) if deleted else User.deleted_at.is_(None))  # soft-deleted people have their own list
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(func.lower(User.email).like(like) | func.lower(User.name).like(like))
    if role:
        stmt = stmt.where(User.role == role)
    audit(db, who, "list_users", None, f"q={q or ''} role={role or ''}")
    db.commit()
    counts = _operations(db)
    return [_staff_user(u, counts.get(u.id, 0)) for u in db.scalars(stmt)]


@router.patch("/admin/users/{user_id}", response_model=StaffUserOut)
def patch_user(user_id: int, body: UserPatch, who: User = Depends(require(ADMIN)), db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if u is None:
        raise ApiError(404, "Пользователь не найден")
    admins = db.scalar(select(func.count()).select_from(User).where(User.role == ADMIN, User.is_active.is_(True)))
    if body.role is not None:
        if body.role not in ROLES:
            raise ApiError(422, f"Роль: одна из {', '.join(ROLES)}")
        if u.id == who.id and body.role != ADMIN:
            raise ApiError(422, "Нельзя снять роль администратора с самого себя")
        if u.role == ADMIN and body.role != ADMIN and admins <= 1:
            raise ApiError(422, "Нельзя снять роль с последнего администратора")
        if body.role != u.role:
            audit(db, who, "change_role", u.id, f"{u.role} -> {body.role}")
            u.role = body.role
            revoke_sessions(db, u.id)  # the new role applies at the next sign-in
    if body.isActive is not None and body.isActive != u.is_active:
        if u.deleted_at is not None:
            raise ApiError(422, "Пользователь удалён: сначала восстановите его")
        if u.id == who.id:
            raise ApiError(422, "Нельзя заблокировать самого себя")
        if not body.isActive and u.role == ADMIN and admins <= 1:
            raise ApiError(422, "Нельзя заблокировать последнего администратора")
        audit(db, who, "unblock_user" if body.isActive else "block_user", u.id)
        u.is_active = body.isActive
        if not body.isActive:
            revoke_sessions(db, u.id)
    db.commit()
    return _staff_user(u, _operations(db, u.id).get(u.id, 0))


# ---- one user: card, password, sessions, signing in as them, erasure (admin only)
class StaffAccountOut(BaseModel):
    id: int
    bank: str
    name: str
    kind: str | None
    currency: str
    numberMask: str | None
    confirmed: bool
    operations: int


class StaffImportOut(BaseModel):
    at: str
    bank: str
    source: str
    status: str
    parsed: int
    needsReview: int


class UserCardOut(BaseModel):
    user: StaffUserOut
    accounts: list[StaffAccountOut]
    imports: list[StaffImportOut]
    failedImports: list[str]
    sessions: int


class PasswordSetIn(InModel):
    password: str | None = Field(default=None, max_length=200)


class PasswordSetOut(BaseModel):
    temporary: str | None  # shown once, only when the server made it up


class EraseIn(InModel):
    email: str = Field(max_length=255)  # typed again by the admin: the guard against the wrong row


@router.get("/admin/users/{user_id}", response_model=UserCardOut)
def user_card(user_id: int, who: User = Depends(require(ADMIN)), db: Session = Depends(get_db)):
    """Accounts without balances, import results and activity: enough to help, no money and no operation texts."""
    u = _user(db, user_id)
    counts = dict(db.execute(select(Transaction.account_id, func.count()).where(Transaction.user_id == u.id)
                             .group_by(Transaction.account_id)).all())
    accounts = db.scalars(select(Account).where(Account.user_id == u.id).order_by(Account.id))
    imports = db.scalars(select(ImportBatch).where(ImportBatch.user_id == u.id).order_by(ImportBatch.id.desc()).limit(20))
    failed = db.scalars(select(AuditLog.at).where(AuditLog.actor_id == u.id, AuditLog.action == "import_failed")
                        .order_by(AuditLog.id.desc()).limit(10))
    live = db.scalar(select(func.count()).select_from(AuthSession).where(
        AuthSession.user_id == u.id, AuthSession.impersonator_id.is_(None),
        AuthSession.expires_at > datetime.now(timezone.utc)))
    out = UserCardOut(
        user=_staff_user(u, sum(counts.values())),
        accounts=[StaffAccountOut(id=a.id, bank=a.bank, name=a.name, kind=a.kind, currency=a.currency,
                                  numberMask=a.number_mask, confirmed=a.confirmed, operations=counts.get(a.id, 0))
                  for a in accounts],
        imports=[StaffImportOut(at=_iso(b.created_at), bank=b.bank, source=b.source, status=b.status, parsed=b.parsed,
                                needsReview=b.needs_review) for b in imports],
        failedImports=[_iso(at) for at in failed], sessions=live)
    audit(db, who, "view_user_card", u.id)
    db.commit()
    return out


@router.post("/admin/users/{user_id}/password", response_model=PasswordSetOut)
def set_password(user_id: int, body: PasswordSetIn, who: User = Depends(require(ADMIN)), db: Session = Depends(get_db)):
    """Sets a new password, or makes up a temporary one when none is sent. The old one is never shown: only its hash
    is stored. Every session and other way in of the user ends and they are asked to change the password."""
    u = _user(db, user_id)
    if u.id == who.id:
        raise ApiError(422, "Свой пароль меняется в профиле")
    temporary = None if body.password else secrets.token_urlsafe(12)
    password = body.password or temporary
    if why := passwords.problem_with(password, u.email):
        raise ApiError(422, why)
    u.password_hash = hash_password(password)
    u.must_change_password = True
    identities.close_other_doors(db, u)
    audit(db, who, "set_password", u.id, "temporary" if temporary else "typed by admin")
    db.commit()
    return PasswordSetOut(temporary=temporary)


@router.post("/admin/users/{user_id}/logout", response_model=Ok)
def end_user_sessions(user_id: int, who: User = Depends(require(ADMIN)), db: Session = Depends(get_db)):
    u = _user(db, user_id)
    if u.id == who.id:
        raise ApiError(422, "Свои сессии завершаются в профиле")
    revoke_sessions(db, u.id)
    audit(db, who, "force_logout", u.id)
    db.commit()
    return Ok()


@router.post("/admin/users/{user_id}/impersonate", response_model=AuthOut)
def impersonate(user_id: int, request: Request, who: User = Depends(require(ADMIN)), db: Session = Depends(get_db)):
    """A short session (30 minutes) in the user's account. What it cannot do: core/security.IMPERSONATION_NEVER."""
    u = _user(db, user_id)
    if u.id == who.id or u.role == ADMIN:
        raise ApiError(403, "Нельзя войти от имени администратора")
    if not u.is_active or demo_account_off(u.email):
        raise ApiError(422, "Пользователь заблокирован или отключён")
    audit(db, who, "impersonation_start", u.id, f"{int(IMPERSONATION_TTL.total_seconds() // 60)} min")
    own = request.state.session_token
    left = int((_aware(session_of(db, own).expires_at) - datetime.now(timezone.utc)).total_seconds())
    queue_cookie(request, BACK_COOKIE, own, left)  # POST /auth/back makes it the session again
    csrf = sign_in(request, db, u.id, "Администратор сервиса", impersonator_id=who.id)  # commits the row above too
    return AuthOut(csrf=csrf, user=profile.user_out(db, u), onboarded=profile.onboarded(db, u), impersonating=True)


@router.post("/admin/users/{user_id}/erase", response_model=Ok)
def erase_user_data(user_id: int, body: EraseIn, who: User = Depends(require(ADMIN)), db: Session = Depends(get_db)):
    """A person asked to delete their data: the same erasure as DELETE /me. The sign-in stays; it cannot be undone."""
    u = _user(db, user_id)
    if u.id == who.id or u.role == ADMIN:
        raise ApiError(403, "Данные администратора так не удаляются")
    if body.email.strip().lower() != u.email:
        raise ApiError(422, "Email не совпадает")
    audit(db, who, "erase_user_data", u.id)
    profile.erase(db, u)
    db.commit()
    return Ok()


# ---- imports, alerts, health
class FailedImportOut(BaseModel):
    at: str
    userId: int | None
    email: str | None
    detail: str | None


class BankImportsOut(BaseModel):
    bank: str
    done: int
    needsReview: int
    lastAt: str


class ImportsOut(BaseModel):
    banks: list[BankImportsOut]
    failures: list[FailedImportOut]


class AlertOut(BaseModel):
    kind: str  # failed_logins | many_deletions | data_erased | import_failures
    userId: int | None
    email: str | None
    count: int
    lastAt: str


class HealthItemOut(BaseModel):
    key: str  # version | nbk | rate | prices | cpi | backup
    ok: bool | None  # None: nothing to judge (development, or not switched on)
    value: str | None
    at: str | None


FAILED_LOGINS, DELETIONS, IMPORT_FAILURES = 5, 20, 3  # in 24 hours, for one person
ERASURES = ("delete_my_data", "delete_account", "erase_user_data")


def _emails(db: Session, ids) -> dict[int, str]:
    ids = {i for i in ids if i is not None}
    return dict(db.execute(select(User.id, User.email).where(User.id.in_(ids))).all()) if ids else {}


@router.get("/admin/imports", response_model=ImportsOut)
def imports_overview(_: User = Depends(require(ADMIN)), db: Session = Depends(get_db)):
    """Statement imports of the last 30 days: what worked per bank and the latest failures."""
    since = datetime.now(timezone.utc) - timedelta(days=30)
    banks = db.execute(select(ImportBatch.bank, func.count(), func.sum(ImportBatch.needs_review),
                              func.max(ImportBatch.created_at))
                       .where(ImportBatch.source == "pdf", ImportBatch.created_at >= since)
                       .group_by(ImportBatch.bank).order_by(ImportBatch.bank)).all()
    failed = db.scalars(select(AuditLog).where(AuditLog.action == "import_failed", AuditLog.at >= since)
                        .order_by(AuditLog.id.desc()).limit(100)).all()
    emails = _emails(db, (r.actor_id for r in failed))
    return ImportsOut(
        banks=[BankImportsOut(bank=b, done=n, needsReview=r or 0, lastAt=_iso(at)) for b, n, r, at in banks],
        failures=[FailedImportOut(at=_iso(r.at), userId=r.actor_id, email=emails.get(r.actor_id), detail=r.detail)
                  for r in failed])


@router.get("/admin/alerts", response_model=list[AlertOut])
def alerts(_: User = Depends(require(ADMIN)), db: Session = Depends(get_db)):
    """Computed from the journal of the last 24 hours."""
    since = datetime.now(timezone.utc) - timedelta(hours=24)

    def group(column, *where):
        stmt = select(column, func.count(), func.max(AuditLog.at)).where(AuditLog.at >= since, *where).group_by(column)
        return db.execute(stmt).all()

    found = [("failed_logins", i, n, at) for i, n, at in group(AuditLog.subject_id, AuditLog.action == "login_failed")
             if n >= FAILED_LOGINS]
    found += [("many_deletions", i, n, at) for i, n, at in group(AuditLog.actor_id, AuditLog.action.like("delete%"))
              if n >= DELETIONS]
    found += [("data_erased", i, n, at) for i, n, at in
              group(func.coalesce(AuditLog.subject_id, AuditLog.actor_id), AuditLog.action.in_(ERASURES))]
    found += [("import_failures", i, n, at) for i, n, at in group(AuditLog.actor_id, AuditLog.action == "import_failed")
              if n >= IMPORT_FAILURES]
    emails = _emails(db, (i for _, i, _, _ in found))
    return [AlertOut(kind=k, userId=i, email=emails.get(i), count=n, lastAt=_iso(at))
            for k, i, n, at in sorted(found, key=lambda f: f[3], reverse=True)]


@router.get("/admin/health", response_model=list[HealthItemOut])
def health(_: User = Depends(require(ADMIN)), db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    items = [HealthItemOut(key="version", ok=None, value=os.getenv("APP_VERSION") or None, at=None)]

    rate = db.get(FxRate, "USD")
    official = rate is not None and rate.source == "nbk"
    ok = now.date() - rate.rate_date <= timedelta(days=5) if official else (False if settings.nbk_rates else None)
    items.append(HealthItemOut(key="nbk", ok=ok, value=rate.rate_date.isoformat() if official else None,
                               at=_iso(rate.fetched_at) if official else None))

    prices = db.scalar(select(func.max(CityPrice.as_of)).where(CityPrice.source != "demo-seed"))
    run = price_stats.last_run
    failed = [name for name, (done, _) in run.get("results", {}).items() if not done]
    value = ", ".join(x for x in (prices and prices.isoformat(), failed and "ошибка: " + ", ".join(failed)) if x)
    items.append(HealthItemOut(key="prices", ok=not failed if run else None, value=value or None, at=_iso(run.get("at"))))
    cpi = db.scalar(select(func.max(MacroSeries.as_of)).where(MacroSeries.code == "cpi", MacroSeries.source != "demo-seed"))
    items.append(HealthItemOut(key="cpi", ok=None if cpi is None else now.date() - cpi <= timedelta(days=75),
                               value=cpi and cpi.isoformat(), at=None))

    kr = key_rate.current(db, now.date())
    items.append(HealthItemOut(key="rate", ok=None if kr is None and not settings.nbk_rates else bool(kr and not kr["stale"]),
                               value=kr and f'{kr["value"]}% с {kr["asOf"]} ({"вручную" if kr["source"] == "manual" else "nbk"})',
                               at=_iso(key_rate.last_run.get("at"))))

    folder = os.getenv("BACKUP_STATUS_DIR")
    # .dump: made before the dumps were encrypted
    found = [f for mask in ("diploma-*.dump.age", "diploma-*.dump") for f in Path(folder).glob(mask)] if folder else []
    dumps = sorted(found, key=lambda f: f.stat().st_mtime)
    made = datetime.fromtimestamp(dumps[-1].stat().st_mtime, timezone.utc) if dumps else None
    items.append(HealthItemOut(key="backup", ok=None if not folder else bool(made and now - made < timedelta(hours=26)),
                               value=dumps[-1].name if dumps else None, at=_iso(made)))
    return items


# ---- audit
JOURNAL_TZ = ZoneInfo("Asia/Almaty")  # the days of the date filter
CSV_LIMIT = 20000


class AuditOut(BaseModel):
    id: int
    at: str
    actorId: int | None
    actorRole: str
    actorEmail: str | None
    action: str
    subjectId: int | None
    subjectEmail: str | None
    impersonatorId: int | None
    impersonatorEmail: str | None
    detail: str | None


def audit_filter(user: int | None = None, actor: int | None = None, subject: int | None = None,
                 action: str | None = Query(default=None, max_length=60), date_from: date | None = None,
                 date_to: date | None = None):
    """`user`: everything about a person, done by them, to them or in their name."""
    stmt = select(AuditLog).order_by(AuditLog.id.desc())
    if user is not None:
        stmt = stmt.where((AuditLog.actor_id == user) | (AuditLog.subject_id == user) | (AuditLog.impersonator_id == user))
    if actor is not None:
        stmt = stmt.where(AuditLog.actor_id == actor)
    if subject is not None:
        stmt = stmt.where(AuditLog.subject_id == subject)
    if action:
        stmt = stmt.where(AuditLog.action == action)

    def start(d: date) -> datetime:
        return datetime.combine(d, time(), JOURNAL_TZ).astimezone(timezone.utc)

    if date_from and 1900 < date_from.year < 9000:
        stmt = stmt.where(AuditLog.at >= start(date_from))
    if date_to and 1900 < date_to.year < 9000:
        stmt = stmt.where(AuditLog.at < start(date_to + timedelta(days=1)))
    return stmt


def _audit_rows(db: Session, stmt) -> list[AuditOut]:
    rows = db.scalars(stmt).all()
    # addresses are looked up when shown, never stored in the journal: they disappear with a deleted account
    emails = _emails(db, (i for r in rows for i in (r.actor_id, r.subject_id, r.impersonator_id)))
    return [AuditOut(id=r.id, at=_iso(r.at), actorId=r.actor_id, actorRole=r.actor_role, actorEmail=emails.get(r.actor_id),
                     action=r.action, subjectId=r.subject_id, subjectEmail=emails.get(r.subject_id),
                     impersonatorId=r.impersonator_id, impersonatorEmail=emails.get(r.impersonator_id), detail=r.detail)
            for r in rows]


@router.get("/admin/audit", response_model=list[AuditOut])
def audit_log(stmt=Depends(audit_filter), limit: int = Query(default=200, ge=1, le=1000),
              offset: int = Query(default=0, ge=0, le=10**9), _: User = Depends(require(ADMIN)), db: Session = Depends(get_db)):
    return _audit_rows(db, stmt.limit(limit).offset(offset))


@router.get("/admin/audit/actions", response_model=list[str])
def audit_actions(_: User = Depends(require(ADMIN)), db: Session = Depends(get_db)):
    return list(db.scalars(select(AuditLog.action).distinct().order_by(AuditLog.action)))


def _cell(v) -> str:
    s = "" if v is None else str(v)
    return "'" + s if s.startswith(("=", "+", "-", "@")) else s  # a spreadsheet must not run it as a formula


@router.get("/admin/audit/export")
def audit_export(stmt=Depends(audit_filter), who: User = Depends(require(ADMIN)), db: Session = Depends(get_db)):
    """The filtered journal as CSV, newest first, at most 20 000 rows."""
    rows = _audit_rows(db, stmt.limit(CSV_LIMIT))
    out = io.StringIO()
    w = csv.writer(out)
    fields = list(AuditOut.model_fields)
    w.writerow(fields)
    w.writerows([_cell(getattr(r, f)) for f in fields] for r in rows)
    audit(db, who, "export_audit", None, f"rows={len(rows)}")
    db.commit()
    return Response("﻿" + out.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="audit.csv"'})


# ---- system variables: read by everyone signed in (calculations of other modules), written by the admin
class VariableOut(BaseModel):
    key: str
    category: str
    titleRu: str
    unit: str | None
    value: object
    version: int
    updatedAt: str


class VariableVersionOut(BaseModel):
    version: int
    value: object
    note: str | None
    changedAt: str
    changedBy: int | None


class VariableIn(InModel):
    value: object = None
    category: str | None = Field(default=None, max_length=40)
    titleRu: str | None = Field(default=None, max_length=200)
    unit: str | None = Field(default=None, max_length=30)
    note: str | None = Field(default=None, max_length=300)


def _not_feature(key: str) -> None:
    """Switches of functions hold lists of people: they are read and changed only in their own panel (routers/features.py)."""
    if key.startswith(FEATURE_PREFIX):
        raise ApiError(404, "Переменная не найдена")


def _var_out(v: SystemVariable) -> VariableOut:
    return VariableOut(key=v.key, category=v.category, titleRu=v.title_ru, unit=v.unit, value=v.value, version=v.version,
                       updatedAt=v.updated_at.isoformat())


@router.get("/system/variables", response_model=list[VariableOut])
def variables(category: str | None = None, _: User = Depends(principal), db: Session = Depends(get_db)):
    stmt = select(SystemVariable).where(~SystemVariable.key.startswith(FEATURE_PREFIX)).order_by(SystemVariable.category, SystemVariable.key)
    if category:
        stmt = stmt.where(SystemVariable.category == category)
    return [_var_out(v) for v in db.scalars(stmt)]


@router.get("/system/variables/{key}", response_model=VariableOut)
def variable(key: str, _: User = Depends(principal), db: Session = Depends(get_db)):
    _not_feature(key)
    v = db.scalar(select(SystemVariable).where(SystemVariable.key == key))
    if v is None:
        raise ApiError(404, "Переменная не найдена")
    return _var_out(v)


@router.get("/system/variables/{key}/versions", response_model=list[VariableVersionOut])
def variable_versions(key: str, _: User = Depends(principal), db: Session = Depends(get_db)):
    _not_feature(key)
    v = db.scalar(select(SystemVariable).where(SystemVariable.key == key))
    if v is None:
        raise ApiError(404, "Переменная не найдена")
    rows = db.scalars(select(SystemVariableVersion).where(SystemVariableVersion.variable_id == v.id)
                      .order_by(SystemVariableVersion.version.desc()))
    return [VariableVersionOut(version=r.version, value=r.value, note=r.note, changedAt=r.changed_at.isoformat(),
                               changedBy=r.changed_by) for r in rows]


@router.put("/admin/variables/{key}", response_model=VariableOut)
def set_variable(key: str, body: VariableIn, who: User = Depends(require(ADMIN)), db: Session = Depends(get_db)):
    key = sysvars.check_key(key)
    _not_feature(key)
    if body.category is not None and body.category not in sysvars.CATEGORIES:
        raise ApiError(422, f"Категория: одна из {', '.join(sysvars.CATEGORIES)}")
    if len(json.dumps(body.value, default=str)) > 20000:
        raise ApiError(422, "Значение слишком большое")
    spend_strategy.check_variable(db, key, body.value)  # strategy.* — range of the window and the threshold (SoT-015)
    nudges.check_variable(db, key, body.value)
    limit_inputs.check_variable(db, key, body.value)  # limit.*, income.grace_days, fx.buffer
    macro_feed.check_variable(db, key, body.value)  # macro.*
    key_rate.check_variable(db, key, body.value)  # rate.manual
    gap_radar.check_variable(db, key, body.value)  # radar.* — 0 < small < deep ≤ 100
    v = sysvars.put(db, key, body.value, who.id, category=body.category, title_ru=body.titleRu, unit=body.unit, note=body.note)
    audit(db, who, "set_variable", None, f"{key} v{v.version}")
    db.commit()
    return _var_out(v)


# ---- scenario and event reference
class ScenarioOut(BaseModel):
    id: str
    kind: str
    category: str
    titleRu: str
    active: bool
    version: int
    updatedAt: str
    data: dict | None = None


class ActiveIn(InModel):
    active: bool


def _scn_out(r: ScenarioEntry, full: bool) -> ScenarioOut:
    return ScenarioOut(id=r.id, kind=r.kind, category=r.category, titleRu=r.title_ru, active=r.active, version=r.version,
                       updatedAt=r.updated_at.isoformat(), data=r.data if full else None)


@router.get("/system/scenarios", response_model=list[ScenarioOut])
def scenarios(kind: str | None = None, all: bool = False, who: User = Depends(principal), db: Session = Depends(get_db)):
    """Active entries for everyone signed in; `all=1` (inactive too) is for the admin."""
    stmt = select(ScenarioEntry).where(ScenarioEntry.source != "catalog").order_by(ScenarioEntry.kind, ScenarioEntry.id)
    if not (all and who.role == ADMIN):
        stmt = stmt.where(ScenarioEntry.active.is_(True))
    if kind:
        stmt = stmt.where(ScenarioEntry.kind == kind)
    return [_scn_out(r, True) for r in db.scalars(stmt)]


async def _read_json(file: UploadFile):
    raw = await file.read(MAX_SCENARIO_FILE + 1)
    if len(raw) > MAX_SCENARIO_FILE:
        raise ApiError(413, "Файл больше 2 МБ")
    try:
        return json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError):
        raise ApiError(422, "Файл не разобрался как JSON (UTF-8)") from None


def _public(report: dict) -> dict:
    return {k: v for k, v in report.items() if k != "records"}


@router.post("/admin/scenarios/validate")
async def validate_scenarios(file: UploadFile = File(...), _: User = Depends(require(ADMIN)), db: Session = Depends(get_db)):
    """Report only; nothing is saved."""
    return _public(scn.validate_batch(db, await _read_json(file)))


@router.post("/admin/scenarios/import")
async def import_scenarios(file: UploadFile = File(...), skip_invalid: bool = False, who: User = Depends(require(ADMIN)),
                           db: Session = Depends(get_db)):
    """All or nothing by default; with skip_invalid=1 the valid records are saved and the rest are reported."""
    report = scn.validate_batch(db, await _read_json(file))
    if not report["records"] or (not report["ok"] and not skip_invalid):
        return {**_public(report), "saved": False, "created": 0, "updated": 0}
    created, updated = scn.apply(db, report["records"], who.id)
    audit(db, who, "import_scenarios", None, f"created {created}, updated {updated}, rejected {report['total'] - report['valid']}")
    db.commit()
    return {**_public(report), "saved": True, "created": created, "updated": updated}


@router.patch("/admin/scenarios/{scenario_id}", response_model=ScenarioOut)
def set_scenario_active(scenario_id: str, body: ActiveIn, who: User = Depends(require(ADMIN)), db: Session = Depends(get_db)):
    r = db.get(ScenarioEntry, scenario_id)
    if r is None:
        raise ApiError(404, "Сценарий не найден")
    r.active = body.active
    audit(db, who, "scenario_on" if body.active else "scenario_off", None, scenario_id)
    db.commit()
    return _scn_out(r, True)
