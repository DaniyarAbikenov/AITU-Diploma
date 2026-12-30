"""«Мой путь»: five stations, daily actions, XP and level, kept on the server.

A station is passed when the user's own data satisfies its condition (the same objects the screens read, nothing
typed in by hand). Passing is recorded once in `progress_awards` (unique per user and station), so repeating the
action, a second tab or two requests at once never pay twice. An award is never taken back: a later change of the
data (an account removed, a balance gone stale) does not take XP away, there are no streaks and no penalties.

Daily actions work the same way with a day in the key (`act:<id>:<date>`): each pays once a day, all of them together
not more than CAP_XP a day. Only «visit» is taken on the client's word; the rest are read from the user's data.
"""
import threading
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import distinct, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import respcache
from app.core.config import as_of, today_in
from app.domain.months import add_months
from app.insights.snapshot import Snapshot
from app.models import (
    AccountCheckpoint,
    AuditLog,
    GoalContribution,
    ImportBatch,
    ProgressAward,
    Transaction,
    TransactionEdit,
    User,
)
from app.services import accounts as acc_svc
from app.services import money_plan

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
    {"id": "reserve", "label": "Запас", "skill": "Финансовый запас", "xp": 30,
     "hint": "Накопите денег хотя бы на месяц обязательных расходов."},
    {"id": "month", "label": "Итог месяца", "skill": "Разбор месяца", "xp": 30,
     "hint": f"Проверьте категории операций за прошлый месяц: операции не меньше чем в {MONTH_DAYS} днях."},
]
BY_ID = {s["id"]: s for s in STATIONS}

CAP_XP = 10  # all daily actions together pay at most this much a day
# id, label, xp; the order decides who gets the rest of the cap
ACTIONS: list[dict] = [
    {"id": "visit", "label": "Заглянули", "xp": 1},
    {"id": "balance", "label": "Обновили остаток", "xp": 2},
    {"id": "ops", "label": "Внесли трату или выписку", "xp": 3},
    {"id": "cats", "label": "Разобрали категории", "xp": 1},
    {"id": "confirm", "label": "Подтвердили доход или платёж", "xp": 2},
    {"id": "goal", "label": "Пополнили цель", "xp": 3},
    {"id": "saved", "label": "Вчера уложились в сумму на день", "xp": 2},
]
# the journal (core/activity) keeps no confirmation dates of its own: these writes count as one
CONFIRMING = {"add_income", "update_income", "add_obligation", "update_obligation", "mark_paid", "pick_payment",
              "pick_receipt"}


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


# ---- daily actions: each reads what happened today

def _on(ts: datetime, u: User, day: date) -> bool:
    """The moment falls on this day of the user's time zone (the database may drop the UTC mark)."""
    return today_in(u.timezone, ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)) == day


def _since(day: date) -> datetime:
    return datetime(day.year, day.month, day.day, tzinfo=timezone.utc) - timedelta(days=1)


def _journal(s: Snapshot) -> set[str]:
    """What the user did today by the journal (an admin's work under their name does not count)."""
    rows = s.db.execute(select(AuditLog.action, AuditLog.at).where(
        AuditLog.actor_id == s.user.id, AuditLog.impersonator_id.is_(None), AuditLog.at >= _since(s.as_of)))
    return {action for action, at in rows if _on(at, s.user, s.as_of)}


def _edits(s: Snapshot) -> list[TransactionEdit]:
    rows = s.db.scalars(select(TransactionEdit).where(TransactionEdit.user_id == s.user.id,
                                                      TransactionEdit.created_at >= _since(s.as_of)))
    return [e for e in rows if _on(e.created_at, s.user, s.as_of)]


def _balance(s: Snapshot) -> bool:
    return s.db.scalar(select(func.count()).select_from(AccountCheckpoint).where(
        AccountCheckpoint.user_id == s.user.id, AccountCheckpoint.as_of == s.as_of)) > 0


def _ops(s: Snapshot) -> bool:
    if any(e.action == "create" for e in _edits(s)):
        return True
    imports = s.db.scalars(select(ImportBatch.created_at).where(
        ImportBatch.user_id == s.user.id, ImportBatch.parsed > 0, ImportBatch.created_at >= _since(s.as_of)))
    return any(_on(at, s.user, s.as_of) for at in imports)


def _cats(s: Snapshot) -> bool:
    return "bulk_categorize" in _journal(s) or any(
        e.action == "update" and e.before and e.after and e.before.get("category") != e.after.get("category")
        for e in _edits(s))


def _confirm(s: Snapshot) -> bool:
    return bool(_journal(s) & CONFIRMING)


def _goal(s: Snapshot) -> bool:
    return s.db.scalar(select(func.count()).select_from(GoalContribution).where(
        GoalContribution.user_id == s.user.id, GoalContribution.on == s.as_of,
        GoalContribution.applied_minor > 0)) > 0


def _saved(s: Snapshot) -> bool:
    """Yesterday's everyday spending (no payments, loans or savings) fits the daily limit with needs included. With no
    operation of yesterday there is nothing to judge by, so nothing is paid."""
    day = s.as_of - timedelta(days=1)
    limit = s.limit_daily_minor
    if not limit or not any(s.day(t) == day for t in s.transactions):
        return False
    return sum(v for _, v, _ in money_plan.everyday_ops(s, day, day) if v) <= limit


DONE_TODAY = {"balance": _balance, "ops": _ops, "cats": _cats, "confirm": _confirm, "goal": _goal, "saved": _saved}


def _action_key(action_id: str, day: date) -> str:
    return f"act:{action_id}:{day.isoformat()}"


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
    today = as_of(u)
    now = [(a, awards.get(_action_key(a["id"], today))) for a in ACTIONS]
    before = [(a, awards.get(_action_key(a["id"], today - timedelta(days=1)))) for a in ACTIONS]
    return {"xp": total, "level": level, "levelXp": in_level, "levelSize": LEVEL_XP, "current": current,
            "today": [{"id": a["id"], "label": a["label"], "xp": a["xp"] if got is None else got.xp,
                       "done": got is not None} for a, got in now],
            "todayXp": sum(got.xp for _, got in now if got), "capXp": CAP_XP,
            "yesterday": [{"id": a["id"], "label": a["label"], "xp": got.xp} for a, got in before if got],
            "stations": rows, "companionHidden": u.companion_hidden, "model": MODEL}


def _pay(db: Session, u: User, awards: dict[str, ProgressAward], key: str, xp: int, day: date) -> bool:
    row = ProgressAward(user_id=u.id, key=key, xp=xp, awarded_on=day)
    try:
        with db.begin_nested():  # a parallel request may have paid already: the unique key refuses the second
            db.add(row)
            db.flush()
    except IntegrityError:
        return False
    awards[key] = row
    return True


# What the last full check of a person saw: (their day, data generation). While neither moved, the stations and the
# actions read from data cannot have changed, so the check (which builds a whole Snapshot, seconds on a big account)
# is skipped. The overview asks twice on every open (sync and event), and only «visit» comes from the client.
_checked: dict[int, tuple[date, tuple[int, int]]] = {}
_locks: dict[int, threading.Lock] = {}


def _unchanged(u: User, day: date, gen: tuple[int, int]) -> bool:
    return _checked.get(u.id) == (day, gen)


def _empty(db: Session, u: User, awards: dict[str, ProgressAward] | None = None) -> dict:
    out = state(db, u, awards)
    out["new"], out["newActions"], out["levelUp"] = [], [], False
    return out


def _visit_only(db: Session, u: User, day: date) -> dict:
    """Only «the overview was opened»: no data to read, so no Snapshot."""
    awards = awards_of(db, u)
    key = _action_key("visit", day)
    done: list[dict] = []
    if key not in awards:
        paid = sum(x.xp for k, x in awards.items() if k.startswith("act:") and x.awarded_on == day)
        xp = min(1, max(0, CAP_XP - paid))
        if _pay(db, u, awards, key, xp, day):
            done.append({"id": "visit", "label": "Заглянули", "xp": xp})
            db.commit()
    out = _empty(db, u, awards)
    out["newActions"] = done
    return out


def sync(db: Session, u: User, visit: bool = False) -> dict:
    """Pays for every station and every action of today that is met and was not paid yet. Safe to call as often as
    you like. `visit`: the user opened the overview."""
    day = as_of(u)
    with _locks.setdefault(u.id, threading.Lock()):  # the second of two parallel asks waits and then finds nothing to do
        gen = respcache.generation(u.id)
        if _unchanged(u, day, gen):
            return _visit_only(db, u, day) if visit else _empty(db, u)
        out = _full(db, u, visit)
        _checked[u.id] = (day, gen)
        return out


def _full(db: Session, u: User, visit: bool) -> dict:
    awards = awards_of(db, u)
    before_level = level_of(sum(a.xp for a in awards.values()))[0]
    snap = Snapshot(db, u)
    new = [{"id": st["id"], "label": st["label"], "xp": st["xp"]} for st in STATIONS
           if st["id"] not in awards and CONDITIONS[st["id"]](snap)
           and _pay(db, u, awards, st["id"], st["xp"], snap.as_of)]
    done: list[dict] = []
    for a in ACTIONS:
        key = _action_key(a["id"], snap.as_of)
        if key in awards or not (visit if a["id"] == "visit" else DONE_TODAY[a["id"]](snap)):
            continue
        paid = sum(x.xp for k, x in awards.items() if k.startswith("act:") and x.awarded_on == snap.as_of)
        xp = min(a["xp"], max(0, CAP_XP - paid))  # over the cap the action is still marked done
        if _pay(db, u, awards, key, xp, snap.as_of):
            done.append({"id": a["id"], "label": a["label"], "xp": xp})
    if new or done:
        db.commit()
    out = state(db, u, awards)
    out["new"] = new
    out["newActions"] = done
    out["levelUp"] = out["level"] > before_level
    return out
