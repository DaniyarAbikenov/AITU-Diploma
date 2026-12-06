"""Staff and system endpoints. Operators read, admins manage. Every change is written to the audit log."""
import json

from fastapi import APIRouter, Depends, File, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.errors import ApiError
from app.core.roles import ADMIN, OPERATOR, ROLES, audit, require
from app.core.security import principal, revoke_sessions
from app.models import AuditLog, ScenarioEntry, SystemVariable, SystemVariableVersion, User
from app.schemas import InModel
from app.services import scenario_reference as scn
from app.services import sysvars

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


class UserPatch(InModel):
    role: str | None = None
    isActive: bool | None = None


def _staff_user(u: User) -> StaffUserOut:
    return StaffUserOut(id=u.id, email=u.email, name=u.name, role=u.role, isActive=u.is_active,
                        createdAt=u.created_at.isoformat(), consentAt=u.consent_at.isoformat() if u.consent_at else None)


@router.get("/admin/users", response_model=list[StaffUserOut])
def list_users(q: str | None = Query(default=None, max_length=100), role: str | None = None,
               who: User = Depends(require(ADMIN, OPERATOR)), db: Session = Depends(get_db)):
    stmt = select(User).order_by(User.id)
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(func.lower(User.email).like(like) | func.lower(User.name).like(like))
    if role:
        stmt = stmt.where(User.role == role)
    audit(db, who, "list_users", None, f"q={q or ''} role={role or ''}")
    db.commit()
    return [_staff_user(u) for u in db.scalars(stmt)]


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
        if u.id == who.id:
            raise ApiError(422, "Нельзя заблокировать самого себя")
        if not body.isActive and u.role == ADMIN and admins <= 1:
            raise ApiError(422, "Нельзя заблокировать последнего администратора")
        audit(db, who, "unblock_user" if body.isActive else "block_user", u.id)
        u.is_active = body.isActive
        if not body.isActive:
            revoke_sessions(db, u.id)
    db.commit()
    return _staff_user(u)


# ---- audit
class AuditOut(BaseModel):
    id: int
    at: str
    actorId: int | None
    actorRole: str
    action: str
    subjectId: int | None
    detail: str | None


@router.get("/admin/audit", response_model=list[AuditOut])
def audit_log(actor: int | None = None, subject: int | None = None, limit: int = Query(default=200, ge=1, le=1000),
              offset: int = Query(default=0, ge=0, le=10**9), _: User = Depends(require(ADMIN)), db: Session = Depends(get_db)):
    stmt = select(AuditLog).order_by(AuditLog.id.desc()).limit(limit).offset(offset)
    if actor is not None:
        stmt = stmt.where(AuditLog.actor_id == actor)
    if subject is not None:
        stmt = stmt.where(AuditLog.subject_id == subject)
    return [AuditOut(id=r.id, at=r.at.isoformat(), actorId=r.actor_id, actorRole=r.actor_role, action=r.action,
                     subjectId=r.subject_id, detail=r.detail) for r in db.scalars(stmt)]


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


def _var_out(v: SystemVariable) -> VariableOut:
    return VariableOut(key=v.key, category=v.category, titleRu=v.title_ru, unit=v.unit, value=v.value, version=v.version,
                       updatedAt=v.updated_at.isoformat())


@router.get("/system/variables", response_model=list[VariableOut])
def variables(category: str | None = None, _: User = Depends(principal), db: Session = Depends(get_db)):
    stmt = select(SystemVariable).order_by(SystemVariable.category, SystemVariable.key)
    if category:
        stmt = stmt.where(SystemVariable.category == category)
    return [_var_out(v) for v in db.scalars(stmt)]


@router.get("/system/variables/{key}", response_model=VariableOut)
def variable(key: str, _: User = Depends(principal), db: Session = Depends(get_db)):
    v = db.scalar(select(SystemVariable).where(SystemVariable.key == key))
    if v is None:
        raise ApiError(404, "Переменная не найдена")
    return _var_out(v)


@router.get("/system/variables/{key}/versions", response_model=list[VariableVersionOut])
def variable_versions(key: str, _: User = Depends(principal), db: Session = Depends(get_db)):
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
    if body.category is not None and body.category not in sysvars.CATEGORIES:
        raise ApiError(422, f"Категория: одна из {', '.join(sysvars.CATEGORIES)}")
    if len(json.dumps(body.value, default=str)) > 20000:
        raise ApiError(422, "Значение слишком большое")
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
