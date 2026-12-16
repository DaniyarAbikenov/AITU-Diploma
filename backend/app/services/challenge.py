"""The weekly challenge: one category, a limit for seven days, and what came of it. The spending is that of the
app's one rule (services/subcategories.spent over services/analytics); it is known once a statement brings it."""
from datetime import date, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import as_of
from app.core.errors import ApiError
from app.core.money import to_major, to_minor
from app.insights.snapshot import Snapshot
from app.models import Challenge, Transaction, User
from app.services import categories, subcategories
from app.services.accounts import eff_date, is_cashflow

DAYS = 7
BEFORE = 28  # the usual week is the average of the four before the start
# money the person cannot simply spend less of in a week, or that is not spending at all
NOT_OFFERED = {"savings", "credit", "taxes", "housing", "transfers", "other", "income"}


def _by_category(db: Session, user: User, first: date, last: date) -> dict[str, int]:
    out: dict[str, int] = {}
    for x in subcategories.spent(db, user, first, last):
        out[x.category] = out.get(x.category, 0) + x.amount_minor
    return out


def _usual_week(db: Session, user: User, start: date) -> dict[str, int]:
    weeks = BEFORE // DAYS
    before = _by_category(db, user, start - timedelta(days=BEFORE), start - timedelta(days=1))
    return {k: v // weeks for k, v in before.items() if k not in NOT_OFFERED}


def choices(db: Session, user: User) -> list[dict]:
    """The categories with spending in the last four weeks, the largest first, with a limit a fifth below usual."""
    names = categories.names(db, user.id)
    usual = _usual_week(db, user, as_of(user))
    step = 50_000  # 500 ₸
    return [{"category": k, "name": names.get(k, k), "usual": to_major(v),
             "suggested": to_major(max(step, v * 4 // 5 // step * step))}
            for k, v in sorted(usual.items(), key=lambda x: -x[1]) if v > 0]


def current(db: Session, user: User) -> Challenge | None:
    return db.scalar(select(Challenge).where(Challenge.user_id == user.id))


def start(db: Session, user: User, category: str, limit: float) -> None:
    if category not in {c["category"] for c in choices(db, user)}:
        raise ApiError(422, "По этой категории за последние четыре недели нет трат")
    stop(db, user)
    db.add(Challenge(user_id=user.id, category_id=category, limit_minor=to_minor(limit), starts_on=as_of(user)))


def stop(db: Session, user: User) -> None:
    db.execute(delete(Challenge).where(Challenge.user_id == user.id))


def state(db: Session, user: User) -> dict | None:
    c = current(db, user)
    if c is None:
        return None
    today = as_of(user)
    last = c.starts_on + timedelta(days=DAYS - 1)
    spent = _by_category(db, user, c.starts_on, min(today, last)).get(c.category_id, 0)
    usual = _usual_week(db, user, c.starts_on).get(c.category_id, 0)
    finished = today > last
    # the week can only be judged once the operations of its end have arrived
    latest = db.scalar(select(func.max(eff_date)).select_from(Transaction)
                       .where(Transaction.user_id == user.id, is_cashflow()))
    known = latest is not None and str(latest)[:10] >= last.isoformat()
    saved = max(0, usual - spent) if finished and known else None
    gain = None
    essential = Snapshot(db, user).essential_minor
    if saved and essential and essential > 0:
        gain = saved * 30 // essential
    return {"category": c.category_id, "name": categories.names(db, user.id).get(c.category_id, c.category_id),
            "limit": to_major(c.limit_minor), "spent": to_major(spent), "usual": to_major(usual),
            "startsOn": c.starts_on.isoformat(), "endsOn": last.isoformat(),
            "daysLeft": max(0, (last - today).days + 1), "finished": finished, "known": known,
            "saved": None if saved is None else to_major(saved), "reserveDays": gain}
