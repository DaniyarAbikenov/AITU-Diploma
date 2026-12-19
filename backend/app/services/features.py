"""The state of the switchable functions: who sees what, changes with versions, the way back.

Stored as the system variable `feature.<key>`: {"on", "audience", "users", "choice", "text"}. The server decides
(`gate` on a router, `allowed` elsewhere); the client only hides what is closed. An administrator sees a function that is
on for anybody, so a new one can be tried before the others get it."""
from fastapi import Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.errors import ApiError
from app.core.security import principal
from app.features import AUDIENCES, BY_KEY, FEATURES, PREFIX, SECTIONS, Feature
from app.models import SystemVariable, SystemVariableVersion, User
from app.services import sysvars

MAX_TEXT = 500
MAX_USERS = 100
OFF_TEXT = "Эта функция сейчас отключена"
MAINTENANCE_TEXT = "Идут технические работы. Данные на месте, зайдите немного позже."
REGISTRATION_TEXT = "Регистрация сейчас закрыта"


def default(f: Feature) -> dict:
    return {"on": f.default, "audience": "all", "users": [], "choice": f.choices[0][0] if f.choices else None, "text": ""}


def clean(f: Feature, raw) -> dict:
    """A stored value in full form; anything that is not what it should be falls back to the default of the code."""
    out = default(f)
    if not isinstance(raw, dict):
        return out
    if isinstance(raw.get("on"), bool) and not f.choices:
        out["on"] = raw["on"]
    if f.audience and raw.get("audience") in AUDIENCES:
        out["audience"] = raw["audience"]
        if raw["audience"] == "users" and isinstance(raw.get("users"), list):
            out["users"] = [x for x in raw["users"] if isinstance(x, int)][:MAX_USERS]
    if raw.get("choice") in [c for c, _ in f.choices]:
        out["choice"] = raw["choice"]
    if f.text and isinstance(raw.get("text"), str):
        out["text"] = raw["text"].strip()[:MAX_TEXT]
    return out


def states(db: Session) -> dict[str, dict]:
    """Every feature's state: one query."""
    rows = dict(db.execute(select(SystemVariable.key, SystemVariable.value)
                           .where(SystemVariable.key.startswith(PREFIX, autoescape=True))).all())
    return {f.key: clean(f, rows.get(PREFIX + f.key)) for f in FEATURES}


def state(db: Session, key: str) -> dict:
    return clean(BY_KEY[key], sysvars.get(db, PREFIX + key))


def sees(s: dict, u: User | None) -> bool:
    if not s["on"]:
        return False
    if s["audience"] == "all":
        return True
    return u is not None and (u.role == "admin" or (s["audience"] == "users" and u.id in s["users"]))


def allowed(db: Session, u: User | None, key: str) -> bool:
    return sees(state(db, key), u)


def closed_tabs(db: Session, u: User) -> set[str]:
    """Views this person cannot open: nothing may send them there (notifications, smart cards)."""
    now = states(db)
    return {t for f in FEATURES if f.tabs and not sees(now[f.key], u) for t in f.tabs}


def for_user(db: Session, u: User) -> dict:
    now = states(db)
    return {"on": {f.key: sees(now[f.key], u) for f in FEATURES if f.group in ("sections", "functions")},
            "overview": now["overview"]["choice"]}


def public(db: Session) -> dict:
    """What a visitor without a sign-in may know."""
    now = states(db)
    ann, mnt, reg = now["announcement"], now["maintenance"], now["registration"]
    return {"announcement": ann["text"] if ann["on"] and ann["text"] else None,
            "maintenance": (mnt["text"] or MAINTENANCE_TEXT) if mnt["on"] else None,
            "registration": None if reg["on"] else (reg["text"] or REGISTRATION_TEXT)}


def gate(key: str):
    """Dependency: refuses the request while the function is closed for the person who signed in."""
    BY_KEY[key]  # a typo fails at start, not at the first request

    def dep(who: User = Depends(principal), db: Session = Depends(get_db)) -> None:
        if not allowed(db, who, key):
            raise ApiError(403, OFF_TEXT, code="feature_off")
    return dep


def check_registration(db: Session) -> None:
    s = state(db, "registration")
    if not s["on"]:
        raise ApiError(403, s["text"] or REGISTRATION_TEXT, code="feature_off")


def words(f: Feature, s: dict) -> str:
    """A state in words, for the journal."""
    if f.choices:
        return dict(f.choices)[s["choice"]]
    if not s["on"]:
        return "выключено"
    who = {"all": "", "admins": " (администраторам)", "users": f" (выбранным: {len(s['users'])})"}[s["audience"]]
    return "включено" + who


def save(db: Session, key: str, value: dict, who: User, note: str | None = None) -> tuple[dict, dict]:
    """Writes a new version and returns (before, after). The caller commits. The first change also keeps the state the
    code gave as version 1, so there is always something to go back to."""
    f = BY_KEY[key]
    before, after = state(db, key), clean(f, value)
    if f.key in SECTIONS and not (after["on"] and after["audience"] == "all"):
        others = states(db)
        if not any(others[k]["on"] and others[k]["audience"] == "all" for k in SECTIONS if k != key):
            raise ApiError(422, "Хотя бы один раздел должен быть открыт всем")
    if f.key == "announcement" and after["on"] and not after["text"]:
        raise ApiError(422, "Напишите текст объявления")
    if after["audience"] == "users" and not after["users"]:
        raise ApiError(422, "Укажите, кому показывать")
    if after == before:
        raise ApiError(409, "Ничего не изменилось")
    var = PREFIX + key
    if sysvars.get(db, var) is None:
        sysvars.put(db, var, before, None, category="other", title_ru=f.title, note="Как в коде")
    sysvars.put(db, var, after, who.id, note=note)
    return before, after


def versions(db: Session, key: str) -> list[SystemVariableVersion]:
    return list(db.scalars(select(SystemVariableVersion).join(SystemVariable, SystemVariable.id == SystemVariableVersion.variable_id)
                           .where(SystemVariable.key == PREFIX + key).order_by(SystemVariableVersion.version.desc()).limit(30)))
