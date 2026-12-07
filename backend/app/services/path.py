"""«Мой путь»: five stations, XP and level, kept on the server.

A station is passed when the user's own data satisfies its condition (the same objects the screens read, nothing
typed in by hand). Passing is recorded once in `progress_awards` (unique per user and station), so repeating the
action, a second tab or two requests at once never pay twice. An award is never taken back: a later change of the
data (an account removed, a balance gone stale) does not take XP away, there are no streaks and no penalties.
"""
from datetime import timedelta

from sqlalchemy import distinct, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.insights.snapshot import Snapshot
from app.models import AccountCheckpoint, ProgressAward, Transaction, User
from app.services import accounts as acc_svc
from app.services.ledger import add_months

MODEL = "path-1"
LEVEL_XP = 50  # a new level every 50 XP: level = 1 + total // 50
FRESH_DAYS = 7  # "week": a balance is fresh when it is at most this old
MONTH_DAYS = 10  # "month": the previous month counts when operations fall on at least this many days
RESERVE_MONTHS = 1.0  # "reserve": cash covers at least this many months of essential expenses

# id, label, skill, xp, what is needed (shown as it is)
STATIONS: list[dict] = [
    {"id": "accounts", "label": "Счета", "skill": "Учёт денег", "xp": 15,
     "hint": "Добавьте и подтвердите счёт, у которого известен остаток."},
    {"id": "plan", "label": "Первый план", "skill": "Планирование", "xp": 25,
     "hint": "Подтвердите доход и добавьте хотя бы один обязательный платёж."},
    {"id": "week", "label": "Сверка недели", "skill": "Точные остатки", "xp": 25,
     "hint": f"Обновите остаток на каждом счёте после первого ввода: сверка не старше {FRESH_DAYS} дней."},
    {"id": "reserve", "label": "Резерв", "skill": "Финансовый резерв", "xp": 30,
     "hint": "Накопите денег хотя бы на месяц обязательных расходов."},
    {"id": "month", "label": "Итог месяца", "skill": "Разбор месяца", "xp": 30,
     "hint": f"Проверьте категории операций за прошлый месяц: операции не меньше чем в {MONTH_DAYS} днях."},
]
BY_ID = {s["id"]: s for s in STATIONS}


def level_of(total: int) -> tuple[int, int]:
    return 1 + total // LEVEL_XP, total % LEVEL_XP


# ---- conditions: each reads the user's data and answers yes or no

def _accounts(s: Snapshot) -> bool:
    return bool(s.usable_accounts)


def _plan(s: Snapshot) -> bool:
    income = bool(s.confirmed_incomes) or bool(s.user.planned_income_minor)
    payments = any(o.confirmed for o in s.obligations) or bool(s.planned) or bool(s.needs)
    return income and payments


def _week(s: Snapshot) -> bool:
    accs = s.usable_accounts
    if not accs:
        return False
    for a in accs:
        cp = s.checkpoints.get(a.id)
        if cp is None or not (timedelta(0) <= s.as_of - cp.as_of <= timedelta(days=FRESH_DAYS)):
            return False
        # the first balance is the setup, a check is the next one
        if s.db.scalar(select(func.count()).select_from(AccountCheckpoint).where(AccountCheckpoint.account_id == a.id)) < 2:
            return False
    return True


def _reserve(s: Snapshot) -> bool:
    from app.stress import service as stress

    months = stress.cushion(s).get("monthsCash")
    return months is not None and months >= RESERVE_MONTHS


def _month(s: Snapshot) -> bool:
    start = add_months(s.as_of.replace(day=1), -1)
    end = s.as_of.replace(day=1) - timedelta(days=1)
    rows = (Transaction.user_id == s.user.id, Transaction.voided.is_(False),
            acc_svc.eff_date >= start, acc_svc.eff_date <= end)
    days = s.db.scalar(select(func.count(distinct(acc_svc.eff_date))).where(*rows)) or 0
    open_ = s.db.scalar(select(func.count()).select_from(Transaction).where(*rows, Transaction.needs_review.is_(True))) or 0
    return days >= MONTH_DAYS and open_ == 0


CONDITIONS = {"accounts": _accounts, "plan": _plan, "week": _week, "reserve": _reserve, "month": _month}


# ---- state and awards

def awards_of(db: Session, u: User) -> dict[str, ProgressAward]:
    return {a.key: a for a in db.scalars(select(ProgressAward).where(ProgressAward.user_id == u.id))}


def state(db: Session, u: User, awards: dict[str, ProgressAward] | None = None) -> dict:
    awards = awards_of(db, u) if awards is None else awards
    total = sum(a.xp for a in awards.values())
    level, in_level = level_of(total)
    current = next((s["id"] for s in STATIONS if s["id"] not in awards), None)
    rows = [{"id": s["id"], "label": s["label"], "skill": s["skill"], "xp": s["xp"], "hint": s["hint"],
             "status": "done" if s["id"] in awards else "current" if s["id"] == current else "ahead",
             "doneOn": awards[s["id"]].awarded_on.isoformat() if s["id"] in awards else None}
            for s in STATIONS]
    return {"xp": total, "level": level, "levelXp": in_level, "levelSize": LEVEL_XP, "current": current,
            "stations": rows, "companionHidden": u.companion_hidden, "model": MODEL}


def sync(db: Session, u: User) -> dict:
    """Pays for every station whose condition is met and was not paid yet. Safe to call as often as you like."""
    awards = awards_of(db, u)
    before_level = level_of(sum(a.xp for a in awards.values()))[0]
    todo = [s for s in STATIONS if s["id"] not in awards]
    new: list[dict] = []
    if todo:
        snap = Snapshot(db, u)
        for st in todo:
            if not CONDITIONS[st["id"]](snap):
                continue
            row = ProgressAward(user_id=u.id, key=st["id"], xp=st["xp"], awarded_on=snap.as_of)
            try:
                with db.begin_nested():  # a parallel request may have paid already: the unique key refuses the second
                    db.add(row)
                    db.flush()
            except IntegrityError:
                continue
            awards[st["id"]] = row
            new.append({"id": st["id"], "label": st["label"], "xp": st["xp"]})
        if new:
            db.commit()
    out = state(db, u, awards)
    out["new"] = new
    out["levelUp"] = bool(new) and out["level"] > before_level
    return out

