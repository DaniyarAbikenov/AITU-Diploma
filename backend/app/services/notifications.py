"""The notification centre: what needs the person's attention now, gathered from data the app already has. Nothing
is stored here except which notifications were read (`User.notifications_read`).

Sources (each item names its own screen as an address «view?params#block», like the smart cards):
- confirmed monthly payments due within DUE_AHEAD days and not paid yet (`payment_due`), and those whose day passed
  within LATE_DAYS without a payment found (`payment_late`); paid = Snapshot.obligation_left_minor (links and marks);
- one-off and yearly expenses due within DUE_AHEAD days with something left to pay (`planned_due`); overdue ones are
  the smart card R186, not repeated here;
- smart cards that are critical, data errors or gaps (tiers 0–1) and reminders (`engine.REMINDERS`), the same cards as
  /insights/smart after «hide» and «later» (`insight`);
- operations waiting for a category (`review`);
- statements loaded in the last IMPORT_DAYS days (`import`);
- a confirmed income whose last payout is within ENDS_AHEAD days (`income_ends`);
- a monthly limit of «С чего начать экономить» at 80 % or over (`budget`) and a recent expense far above the habit of its
  category (`unusual`), both in services/spend_alerts.py;
- the first day the money runs out before the second upcoming payday (`gap_ahead`, services/gap_radar.py); the
  smart card K023 says the same and is not repeated.

An id names the fact: the payment and its month, the import, the newest operation in review, the insight and its
fingerprint. A read id that is no longer current is forgotten; a fact that changes gets a new id and is unread.
"""
import hashlib
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.money import to_major
from app.domain.months import add_months, month_key
from app.domain.safe_to_spend import deadline, monthly_date
from app.insights import engine
from app.insights.snapshot import Snapshot
from app.models import Account, ImportBatch, Transaction, User
from app.services import dashboard, features, gap_radar, savings_start, spend_alerts
from app.services import plan_money as pm

DUE_AHEAD = 3  # days before a payment's day it shows up
LATE_DAYS = 5  # days after the day an unpaid payment is still named
IMPORT_DAYS = 7
ENDS_AHEAD = 60  # days before the last payout of an income it is named
MAX_READ = 500
MAX_TIPS = 3  # plan, goal and saving tips in the centre at once
LEVELS = ("danger", "warn", "info")


@dataclass
class Item:
    id: str
    kind: str  # payment_due | payment_late | planned_due | insight | review | import | gap_ahead | income_ends | budget | unusual
    level: str  # danger | warn | info
    date: str  # the day it is about (YYYY-MM-DD)
    target: str  # «view?params#block» of the navigator
    facts: dict = field(default_factory=dict)  # the words are composed by the client (lib/notifications.ts)


def _due_dates(day: int, today: date) -> list[date]:
    """The monthly day in last, this and next month: a window near a month's edge crosses it."""
    first = today.replace(day=1)
    return [monthly_date(m.year, m.month, day) for m in (add_months(first, -1), first, add_months(first, 1))]


def payments(s: Snapshot) -> list[Item]:
    out = []
    for o in s.obligations:
        if not o.confirmed:
            continue  # a found payment is a proposal until the person confirms it
        for due in _due_dates(o.day_of_month, s.as_of):
            key = month_key(due)
            last = deadline(due, o.pay_until)
            if due < s.as_of:
                due = last  # past its day: it is late only after the last day it may be paid (the day itself without one)
            days = (due - s.as_of).days
            if not -LATE_DAYS <= days <= DUE_AHEAD:
                continue
            if not o.active_in(key):
                continue
            left = s.obligation_left_minor(o, key)
            if left <= 0:
                continue
            late = days < 0
            out.append(Item(id=f"{'late' if late else 'due'}:ob{o.id}:{key}", kind="payment_late" if late else "payment_due",
                            level="warn" if late or days == 0 else "info", date=due.isoformat(),
                            target=f"payments#obligation-{o.id}",
                            facts={"name": o.name, "amount": to_major(left), "days": days, "obligationKind": o.kind}))
    for p in s.planned:
        if p.direction != "expense":
            continue
        days = (p.due_on - s.as_of).days
        if not 0 <= days <= DUE_AHEAD:
            continue
        left = s.planned_left_minor(p)
        if left <= 0:
            continue
        out.append(Item(id=f"planned:{p.id}:{p.due_on.isoformat()}", kind="planned_due",
                        level="warn" if days == 0 else "info", date=p.due_on.isoformat(), target=f"payments#planned-{p.id}",
                        facts={"name": p.name, "amount": to_major(left), "days": days}))
    return sorted(out, key=lambda i: i.date)


def insights(db: Session, u: User, s: Snapshot) -> list[Item]:
    cards = engine.deliver(db, u, engine.build_cards(s, u.insight_settings or {}), "all")
    out = []
    tips = 0
    for c in cards:
        if not (c.critical or c.tier <= 1 or c.entry_id in engine.REMINDERS):
            # plan, goal and saving tips: the overview no longer has a hints block, the bell carries a few of them
            if tips >= MAX_TIPS:
                continue
            tips += 1
            tip = True
        else:
            tip = False
        out.append(Item(id=f"insight:{c.key}:{c.fingerprint}", kind="insight",
                        level="danger" if c.critical else ("warn" if c.tier <= 1 else "info"), date=s.as_of.isoformat(),
                        target=c.tab, facts={"title": c.title, "text": c.text, "actionLabel": c.action_label,
                                             "key": c.key, "how": c.why.get("how", []), "tip": tip}))
    return out


LEGACY_TARGET = {"/expenses": "transactions", "/debts": "payments", "/goals": "goals", "/settings": "profile"}


def legacy(db: Session, u: User, s: Snapshot, gaps: bool) -> list[Item]:
    """The older forecast-based hints (spending pace, a category growing, personal inflation, a loan ending) that the
    overview used to show: they are tips now, in the savings stream. The «minus soon» one is the radar's gap."""
    try:
        rows = dashboard.insights(db, u)
    except Exception:  # a hint is never worth a failed centre
        return []
    out = []
    for i in rows:
        if i.id == "shortfall" and gaps:
            continue
        out.append(Item(id=f"insight:legacy:{i.id}:{hashlib.md5(i.title.encode()).hexdigest()[:8]}", kind="insight",
                        level="warn" if i.status in ("risk", "warn") else "info", date=s.as_of.isoformat(),
                        target=LEGACY_TARGET.get(i.to, "forecast"),
                        facts={"title": i.title, "text": i.why, "actionLabel": i.action, "key": i.id,
                               "legacy": True, "tip": True}))
    return out


def gap(s: Snapshot) -> list[Item]:
    """The early gap radar's event: one item for the first day the money runs out."""
    n = gap_radar.notification(gap_radar.of(s))
    return [] if n is None else [Item(**n)]


def review(db: Session, u: User, today: date) -> list[Item]:
    count, newest = db.execute(select(func.count(Transaction.id), func.max(Transaction.id)).where(
        Transaction.user_id == u.id, Transaction.needs_review.is_(True), Transaction.voided.is_(False))).one()
    if not count:
        return []
    # the newest operation in the queue: reviewing some keeps it read, a new statement with more makes it unread
    return [Item(id=f"review:{newest}", kind="review", level="info", date=today.isoformat(),
                 target="transactions?review=1#review", facts={"count": count})]


def imports(db: Session, u: User, now: datetime) -> list[Item]:
    since = now - timedelta(days=IMPORT_DAYS)
    names = {a.id: a.name for a in db.scalars(select(Account).where(Account.user_id == u.id))}
    rows = db.scalars(select(ImportBatch).where(ImportBatch.user_id == u.id, ImportBatch.created_at >= since)
                      .order_by(ImportBatch.created_at.desc(), ImportBatch.id.desc()).limit(10))
    out = []
    for b in rows:
        # an upload that went well asks for nothing (its unsorted operations are the review item)
        if not (b.status == "failed" or b.skipped):
            continue
        at = b.created_at if b.created_at.tzinfo else b.created_at.replace(tzinfo=timezone.utc)
        out.append(Item(id=f"import:{b.id}", kind="import", level="warn",
                        date=at.date().isoformat(), target="transactions#imports",
                        facts={"bank": b.bank, "account": names.get(b.account_id), "parsed": b.parsed or 0,
                               "review": b.needs_review or 0, "skipped": b.skipped or 0,
                               "duplicates": b.duplicates or 0, "failed": b.status == "failed",
                               "periodFrom": b.period_from.isoformat() if b.period_from else None,
                               "periodTo": b.period_to.isoformat() if b.period_to else None}))
    return out


def income_ends(s: Snapshot) -> list[Item]:
    """A confirmed income whose last payout is near: what comes in a month gets smaller after it."""
    out = []
    for i in s.confirmed_incomes:
        if i.ends_at is None:
            continue
        year, month = (int(x) for x in i.ends_at.split("-"))
        last = monthly_date(year, month, i.day_of_month)
        if not 0 <= (last - s.as_of).days <= ENDS_AHEAD:
            continue
        out.append(Item(id=f"income_ends:{i.id}:{i.ends_at}", kind="income_ends",
                        level="warn" if (last - s.as_of).days <= 14 else "info", date=last.isoformat(),
                        target="payments#incomes",
                        facts={"name": i.name, "amount": to_major(pm.inc_low(s.db, i, i.ends_at))}))
    return out


def weekly(db: Session, u: User, s: Snapshot) -> list[Item]:
    """The weekly look the person turned on in «С чего начать экономить»: once a week, with the sum."""
    if not savings_start.weekly_on(db, u):
        return []
    spent = savings_start.week_spent(s)
    if spent <= 0:
        return []
    year, week, _ = s.as_of.isocalendar()
    return [Item(id=f"weekly:{year}-{week:02d}", kind="weekly", level="info", date=s.as_of.isoformat(),
                 target="savings", facts={"amount": to_major(spent)})]


def spending(s: Snapshot) -> list[Item]:
    """Limits near or over, and an unusual recent expense. A limit's id carries its month and whether it is near or over,
    so passing it later is a new unread notice; an operation's id is the operation."""
    out = []
    for b in spend_alerts.budgets(s):
        out.append(Item(id=f"budget:{b['kind']}:{b['ref']}:{b['month']}:{'over' if b['over'] else 'near'}", kind="budget",
                        level="warn" if b["over"] else "info", date=s.as_of.isoformat(), target="savings",
                        facts={"name": b["name"], "limit": b["limit"], "spent": b["spent"], "over": b["over"],
                               "targetKind": b["kind"]}))
    for u in spend_alerts.unusual(s):
        out.append(Item(id=f"unusual:tx{u['id']}", kind="unusual", level="warn" if u["strong"] else "info",
                        date=u["day"], target="transactions?month=all",
                        facts={"merchant": u["merchant"], "category": u["category"], "amount": u["amount"],
                               "typical": u["typical"]}))
    return out


def build(db: Session, u: User, now: datetime | None = None) -> list[Item]:
    """Every notification, the most urgent first: danger, warn, info; within a level payments, insights, the review
    queue, imports."""
    now = now or datetime.now(timezone.utc)
    s = Snapshot(db, u)
    gaps = gap(s)
    # one shortage, one notification: the radar's replaces the cards about the same gap
    cards = [i for i in insights(db, u, s) if not (gaps and i.facts.get("key", "").startswith(("K023:", "K181:", "K182:")))]
    cards += legacy(db, u, s, bool(gaps) or any(c.facts.get('key', '').startswith('K023:') for c in cards))
    items = gaps + income_ends(s) + payments(s) + cards + spending(s) + weekly(db, u, s) + review(db, u, s.as_of) + imports(db, u, now)
    closed = features.closed_tabs(db, u)  # nobody is sent to a section the administrator closed for them
    items = [i for i in items if re.split(r"[?#]", i.target)[0] not in closed]
    return sorted(items, key=lambda i: LEVELS.index(i.level))  # stable: the order of the sources stays within a level


def read_ids(u: User) -> set[str]:
    return set(u.notifications_read or [])


def mark_read(u: User, current: list[Item], ids: list[str] | None) -> None:
    """Marks `ids` (all current ones when None) read. Ids that are no longer current are dropped, so the list stays as
    short as the centre; an unknown id is ignored."""
    now = {i.id for i in current}
    keep = (read_ids(u) & now) | (now if ids is None else now & set(ids))
    u.notifications_read = sorted(keep)[:MAX_READ]
