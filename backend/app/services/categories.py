"""The register of categories of one user: the built-in ones, which the user may rename or hide, and their own."""
import uuid

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app.catalog import CATEGORIES, ESSENTIAL
from app.core.errors import ApiError
from app.models import Category, CategoryPref, MerchantRule, Obligation, PlannedPayment, Transaction

# the app itself puts operations here (income, own transfers, savings, unrecognised): they cannot be hidden
SYSTEM = ("income", "transfers", "savings", "other")
COLORS = ("chart-1", "chart-2", "chart-3", "chart-4", "chart-5")
MAX_OWN = 60
_ORDER = {c[0]: i for i, c in enumerate(CATEGORIES)}
_REFERENCES = (Transaction, MerchantRule, Obligation, PlannedPayment)


def rows(db: Session, user_id: int) -> list[Category]:
    """The user's own order when they set one; otherwise built-in categories in catalogue order, then their own by creation."""
    found = db.scalars(select(Category).where(or_(Category.user_id.is_(None), Category.user_id == user_id)))
    place = {cid: p.position for cid, p in prefs(db, user_id).items() if p.position is not None}
    return sorted(found, key=lambda c: (c.id not in place, place.get(c.id, 0), c.user_id is not None,
                                        _ORDER.get(c.id, len(_ORDER)), c.id))


def reorder(db: Session, user_id: int, ids: list[str]) -> None:
    """Save the order of lists: the ids sent come first in that order, the rest keep their relative order after them."""
    if len(set(ids)) != len(ids):
        raise ApiError(422, "Категории в порядке не должны повторяться")
    known = {c.id for c in rows(db, user_id)}
    if unknown := [i for i in ids if i not in known]:
        raise ApiError(422, f"Неизвестная категория: {unknown[0]}")
    ordered = ids + [c.id for c in rows(db, user_id) if c.id not in ids]
    mine = prefs(db, user_id)
    for i, cid in enumerate(ordered):
        pref = mine.get(cid)
        if pref is None:
            pref = CategoryPref(user_id=user_id, category_id=cid, hidden=False)
            db.add(pref)
        pref.position = i
    db.flush()


def prefs(db: Session, user_id: int) -> dict[str, CategoryPref]:
    return {p.category_id: p for p in db.scalars(select(CategoryPref).where(CategoryPref.user_id == user_id))}


def essential_default(category_id: str) -> bool:
    """Necessary by default: the built-in ones in catalog.ESSENTIAL; own categories start as "by choice"."""
    return category_id in ESSENTIAL


def essential_ids(db: Session, user_id: int) -> set[str]:
    """The categories this user counts as necessary (SoT-015): the default unless they switched it. The one answer the
    spending strategies and the category register read."""
    mine = prefs(db, user_id)
    out = set()
    for c in rows(db, user_id):
        own = mine[c.id].essential if c.id in mine else None
        if (essential_default(c.id) if own is None else own):
            out.add(c.id)
    return out


def names(db: Session, user_id: int) -> dict[str, str]:
    """Category id -> the name this user knows it by."""
    mine = prefs(db, user_id)
    return {c.id: (mine[c.id].name if c.id in mine and mine[c.id].name else c.name) for c in rows(db, user_id)}


def get(db: Session, user_id: int, category_id: str) -> Category | None:
    c = db.get(Category, category_id)
    return c if c is not None and c.user_id in (None, user_id) else None


def check(db: Session, user_id: int, category_id: str | None) -> str | None:
    """A category named in a request exists for this user; another user's one reads as unknown."""
    if category_id is not None and get(db, user_id, category_id) is None:
        raise ApiError(422, f"Неизвестная категория: {category_id}")
    return category_id


def used(db: Session, user_id: int) -> dict[str, int]:
    """How many records of the user name each category."""
    out: dict[str, int] = {}
    for model in _REFERENCES:
        stmt = select(model.category_id, func.count()).where(model.user_id == user_id, model.category_id.is_not(None))
        for cid, n in db.execute(stmt.group_by(model.category_id)):
            out[cid] = out.get(cid, 0) + n
    return out


def _free_name(db: Session, user_id: int, name: str, keep: str | None = None) -> str:
    name = " ".join(name.split())
    if not name:
        raise ApiError(422, "Укажите название категории")
    if any(n.casefold() == name.casefold() for cid, n in names(db, user_id).items() if cid != keep):
        raise ApiError(409, f"Категория «{name}» уже есть")
    return name


def create(db: Session, user_id: int, name: str) -> Category:
    own = sum(c.user_id == user_id for c in rows(db, user_id))
    if own >= MAX_OWN:
        raise ApiError(422, f"Своих категорий может быть не больше {MAX_OWN}")
    c = Category(id=f"u{user_id}-{uuid.uuid4().hex[:10]}", user_id=user_id, name=_free_name(db, user_id, name),
                 color=COLORS[own % len(COLORS)], cpi_group=None, fx_sensitivity=0.0)
    db.add(c)
    db.flush()
    return c


def change(db: Session, user_id: int, c: Category, sent: set[str], name: str | None, hidden: bool | None,
           essential: bool | None = None) -> None:
    """Rename, hide, or mark necessary / by choice. For a built-in category the change is the user's own and null brings
    the usual name back; for the flag, null (or the default value) brings the default back."""
    if hidden and c.id in SYSTEM:
        raise ApiError(422, "Эту категорию приложение заполняет само: её нельзя скрыть")
    pref = prefs(db, user_id).get(c.id)
    if pref is None:
        pref = CategoryPref(user_id=user_id, category_id=c.id, hidden=False)
        db.add(pref)
    if "name" in sent:
        if c.user_id is None:
            fresh = None if name is None else _free_name(db, user_id, name, keep=c.id)
            pref.name = None if fresh == c.name else fresh
        else:
            c.name = _free_name(db, user_id, name or "", keep=c.id)
    if hidden is not None:
        pref.hidden = hidden
    if "essential" in sent:
        pref.essential = None if essential is None or essential == essential_default(c.id) else essential
    db.flush()


def remove(db: Session, user_id: int, c: Category, move_to: str | None) -> None:
    """Delete an own category. Records that name it are moved to another one first, so no history is lost."""
    if c.user_id is None:
        raise ApiError(409, "Стандартную категорию удалить нельзя: её можно скрыть или переименовать")
    count = used(db, user_id).get(c.id, 0)
    if count:
        if move_to is None:
            raise ApiError(409, f"В категории есть записи ({count}): выберите, куда их перенести, или скройте категорию")
        if move_to == c.id:
            raise ApiError(422, "Выберите другую категорию")
        check(db, user_id, move_to)
        for model in _REFERENCES:
            db.execute(update(model).where(model.user_id == user_id, model.category_id == c.id).values(category_id=move_to))
    for p in db.scalars(select(CategoryPref).where(CategoryPref.user_id == user_id, CategoryPref.category_id == c.id)):
        db.delete(p)
    db.flush()
    db.delete(c)
