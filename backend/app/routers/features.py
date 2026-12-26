"""Switchable functions: what is open for the person, and the administrator's panel (services/features.py)."""
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.errors import ApiError
from app.core.reauth import confirm_password
from app.core.roles import ADMIN, audit, require
from app.core.security import principal
from app.features import BY_KEY, FEATURES, GROUPS, PREFIX, Feature
from app.models import SystemVariable, User
from app.schemas import InModel
from app.services import features as svc

router = APIRouter(tags=["features"])


class FeaturesOut(BaseModel):
    on: dict[str, bool]
    overview: str


class SiteStateOut(BaseModel):
    """Texts to show; null = nothing to say (registration: null = open)."""
    announcement: str | None
    maintenance: str | None
    registration: str | None
    passkeys: bool = False  # sign-in with a passkey is on: the sign-in page offers it
    oauth: list[str] = []  # outside providers the sign-in page offers (google)
    mail: bool = False  # letters are sent: the page offers «Забыли пароль?» and the confirmation of the address


@router.get("/features", response_model=FeaturesOut)
def my_features(u: User = Depends(principal), db: Session = Depends(get_db)):
    return svc.for_user(db, u)


@router.get("/features/public", response_model=SiteStateOut)
def site_state(db: Session = Depends(get_db)):
    return svc.public(db)


# ---- administrator
class FeatureStateOut(BaseModel):
    on: bool
    audience: str
    users: list[str]  # e-mails
    choice: str | None
    text: str


class ChoiceOut(BaseModel):
    id: str
    title: str


class AdminFeatureOut(BaseModel):
    key: str
    group: str
    groupTitle: str
    title: str
    about: str
    risky: bool
    hasAudience: bool
    hasText: bool
    choices: list[ChoiceOut]
    state: FeatureStateOut
    isDefault: bool
    version: int  # 0 = never changed
    updatedAt: str | None
    updatedBy: str | None


class FeatureVersionOut(BaseModel):
    version: int
    words: str
    text: str
    changedAt: str
    changedBy: str | None
    note: str | None


class FeatureIn(InModel):
    on: bool = True
    audience: str = Field(default="all", pattern="^(all|admins|users)$")
    users: list[str] = Field(default_factory=list, max_length=svc.MAX_USERS)
    choice: str | None = Field(default=None, max_length=40)
    text: str = Field(default="", max_length=svc.MAX_TEXT)
    version: int = Field(ge=0)  # the version the administrator was looking at
    password: str | None = Field(default=None, max_length=128)


class RollbackIn(InModel):
    to: int = Field(ge=1)
    version: int = Field(ge=0)
    password: str | None = Field(default=None, max_length=128)


def _emails(db: Session, ids) -> dict[int, str]:
    ids = {i for i in ids if i}
    return dict(db.execute(select(User.id, User.email).where(User.id.in_(ids))).all()) if ids else {}


def _out(db: Session, f: Feature, state: dict, row: SystemVariable | None, emails: dict[int, str]) -> AdminFeatureOut:
    return AdminFeatureOut(
        key=f.key, group=f.group, groupTitle=GROUPS[f.group], title=f.title, about=f.about, risky=f.risky,
        hasAudience=f.audience, hasText=f.text, choices=[ChoiceOut(id=i, title=t) for i, t in f.choices],
        state=FeatureStateOut(**{**state, "users": [emails[i] for i in state["users"] if i in emails]}),
        isDefault=state == svc.default(f), version=row.version if row else 0,
        updatedAt=row.updated_at.isoformat() if row else None, updatedBy=emails.get(row.updated_by) if row else None)


def _all(db: Session) -> list[AdminFeatureOut]:
    states = svc.states(db)
    rows = {v.key: v for v in db.scalars(select(SystemVariable).where(SystemVariable.key.startswith(PREFIX, autoescape=True)))}
    emails = _emails(db, [i for s in states.values() for i in s["users"]] + [r.updated_by for r in rows.values()])
    return [_out(db, f, states[f.key], rows.get(PREFIX + f.key), emails) for f in FEATURES]


def _feature(key: str) -> Feature:
    if key not in BY_KEY:
        raise ApiError(404, "Такой функции нет")
    return BY_KEY[key]


def _same_version(db: Session, key: str, seen: int) -> None:
    now = db.scalar(select(SystemVariable.version).where(SystemVariable.key == PREFIX + key)) or 0
    if now != seen:
        raise ApiError(409, "Настройку уже изменили. Обновите страницу и повторите")


def _change(db: Session, f: Feature, value: dict, who: User, password: str | None, request: Request, note: str | None = None):
    if f.risky:
        if not password:
            raise ApiError(403, "Введите свой пароль, чтобы подтвердить", code="password_needed")
        confirm_password(db, who, password, request)
    before, after = svc.save(db, f.key, value, who, note)
    same = svc.words(f, before) == svc.words(f, after)
    audit(db, who, "feature_rollback" if note else "set_feature", None,
          f"{f.title}: {svc.words(f, before)} → {'изменены текст или список людей' if same else svc.words(f, after)}")
    db.commit()


@router.get("/admin/features", response_model=list[AdminFeatureOut])
def admin_features(_: User = Depends(require(ADMIN)), db: Session = Depends(get_db)):
    return _all(db)


@router.put("/admin/features/{key}", response_model=list[AdminFeatureOut])
def set_feature(key: str, body: FeatureIn, request: Request, who: User = Depends(require(ADMIN)), db: Session = Depends(get_db)):
    f = _feature(key)
    _same_version(db, key, body.version)
    users: list[int] = []
    if body.audience == "users":
        wanted = {e.strip().lower() for e in body.users if e.strip()}
        found = {e: i for i, e in db.execute(select(User.id, User.email).where(User.email.in_(wanted))).all()}
        if missing := sorted(wanted - set(found)):
            raise ApiError(422, f"Нет такого пользователя: {', '.join(missing[:3])}")
        users = sorted(found.values())
    if f.choices and body.choice not in [c for c, _ in f.choices]:
        raise ApiError(422, "Выберите один из вариантов")
    _change(db, f, {"on": body.on, "audience": body.audience, "users": users, "choice": body.choice, "text": body.text},
            who, body.password, request)
    return _all(db)


@router.get("/admin/features/{key}/versions", response_model=list[FeatureVersionOut])
def feature_versions(key: str, _: User = Depends(require(ADMIN)), db: Session = Depends(get_db)):
    f = _feature(key)
    rows = svc.versions(db, key)
    emails = _emails(db, [r.changed_by for r in rows])
    out = []
    for r in rows:
        s = svc.clean(f, r.value)
        out.append(FeatureVersionOut(version=r.version, words=svc.words(f, s), text=s["text"], note=r.note,
                                     changedAt=r.changed_at.isoformat(), changedBy=emails.get(r.changed_by)))
    return out


@router.post("/admin/features/{key}/rollback", response_model=list[AdminFeatureOut])
def rollback_feature(key: str, body: RollbackIn, request: Request, who: User = Depends(require(ADMIN)),
                     db: Session = Depends(get_db)):
    """Takes the state of an earlier version back as a new version: the history is never rewritten."""
    f = _feature(key)
    _same_version(db, key, body.version)
    old = next((r for r in svc.versions(db, key) if r.version == body.to), None)
    if old is None:
        raise ApiError(404, "Такой версии нет")
    _change(db, f, old.value, who, body.password, request, note=f"Возврат к версии {body.to}")
    return _all(db)
