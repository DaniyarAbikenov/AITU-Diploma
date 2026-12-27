"""Candidates for regular payments: an expense that came again, a week or a month after the last one, for the same
amount. People forget unused subscriptions, so these are shown for the user to pick from; nothing is added by itself.

A merchant is a candidate when its newest two operations are one period apart (a week: 6 to 8 days; a month: the next
calendar month, a day within 3 of it) for the same amount (5 %), and the newest of them is recent. Merchants that the
plan already has (a name, a mask, a tied operation, a similar payment) are left out, "not mine" ones too."""
from collections import defaultdict
from datetime import date
from statistics import median

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.money import to_major, to_minor
from app.models import IncomeLink, Obligation, ObligationLink, Transaction, User
from app.schemas.obligations import ObligationCandidateOut
from app.services import fx, matching
from app.services.accounts import tx_amount, tx_date
from app.services.imports import _same_as_planned

SAME_AMOUNT = 0.05
FRESH_DAYS = {"weekly": 21, "monthly": 45}  # how long before the newest operation of the user the last one may be
WEEKS_IN_MONTH = 52 / 12


def _near(a: int, b: int) -> bool:
    return abs(a - b) <= SAME_AMOUNT * max(a, b)


def _next_month(d: date) -> tuple[int, int]:
    return (d.year + (d.month == 12), d.month % 12 + 1)


def _cadence(ops: list[tuple[date, int]]) -> tuple[str, int, list[tuple[date, int]]] | None:
    """(cadence, periods in a row, the operations of that run) for operations sorted by date, or None."""
    last, prev = ops[-1], ops[-2] if len(ops) > 1 else None
    if prev is None or not _near(last[1], prev[1]):
        return None
    gap = (last[0] - prev[0]).days
    if 6 <= gap <= 8:
        run = [last, prev]
        for earlier in reversed(ops[:-2]):
            if 6 <= (run[-1][0] - earlier[0]).days <= 8 and _near(earlier[1], last[1]):
                run.append(earlier)
            else:
                break
        return "weekly", len(run), run
    if _next_month(prev[0]) == (last[0].year, last[0].month) and abs(last[0].day - prev[0].day) <= 3:
        # a month with two operations of the merchant is not a monthly payment
        months = [(d.year, d.month) for d, _ in ops]
        if months.count((last[0].year, last[0].month)) > 1 or months.count((prev[0].year, prev[0].month)) > 1:
            return None
        run = [last, prev]
        for earlier in reversed(ops[:-2]):
            before = run[-1][0]
            if (earlier[0].year, earlier[0].month) != (before.year - (before.month == 1), (before.month - 2) % 12 + 1) \
                    or abs(earlier[0].day - before.day) > 3 or not _near(earlier[1], last[1]):
                break
            run.append(earlier)
        return "monthly", len(run), run
    return None


def list_candidates(db: Session, user: User) -> list[ObligationCandidateOut]:
    txs = [t for t in db.scalars(select(Transaction).where(
        Transaction.user_id == user.id, Transaction.internal.is_(False), Transaction.voided.is_(False)))
        if tx_amount(t) < 0]
    if not txs:
        return []
    newest = max(tx_date(t) for t in db.scalars(select(Transaction).where(
        Transaction.user_id == user.id, Transaction.voided.is_(False))))
    groups: dict[tuple[str, str], list[Transaction]] = defaultdict(list)
    for t in txs:
        groups[(t.merchant, t.currency or "KZT")].append(t)
    obligations = db.scalars(select(Obligation).where(Obligation.user_id == user.id)).all()
    names = {o.name for o in obligations}  # rejected ones too: a "not mine" is never proposed again
    tied = set(db.scalars(select(ObligationLink.transaction_id).join(Obligation, Obligation.id == ObligationLink.obligation_id)
                          .where(Obligation.user_id == user.id, ObligationLink.rejected.is_(False))))
    tied |= set(db.scalars(select(IncomeLink.transaction_id).where(IncomeLink.user_id == user.id)))
    masks = [r.pattern_key for r in matching.active_rules(db, user)]
    out: list[ObligationCandidateOut] = []
    for (merchant, currency), items in groups.items():
        if merchant in names or (currency != "KZT" and fx.factor(db, currency) is None):
            continue
        if any(matching.matches(k, matching.normalize(merchant)) for k in masks):
            continue
        ops = sorted((tx_date(t), -tx_amount(t)) for t in items)
        found = _cadence(ops)
        if found is None:
            continue
        cadence, periods, run = found
        if (newest - ops[-1][0]).days > FRESH_DAYS[cadence] or any(t.id in tied for t in items):
            continue
        amount = int(median(a for _, a in run))
        monthly = amount if cadence == "monthly" else round(amount * WEEKS_IN_MONTH)
        day = ops[-1][0].day
        if _same_as_planned(obligations, monthly, day, currency):
            continue
        out.append(ObligationCandidateOut(
            merchant=merchant, currency=currency, cadence=cadence, amount=to_major(amount), monthlyAmount=to_major(monthly),
            dayOfMonth=day, lastOn=ops[-1][0].isoformat(), periods=periods))
    return sorted(out, key=lambda c: -c.monthlyAmount)


def dismiss(db: Session, user: User, merchant: str, currency: str) -> None:
    """"Not a regular payment": kept as a rejected one, so the merchant is not proposed again."""
    if db.scalar(select(Obligation.id).where(Obligation.user_id == user.id, Obligation.name == merchant)) is not None:
        return
    db.add(Obligation(user_id=user.id, name=merchant, kind="subscription", amount_minor=to_minor(1), day_of_month=1,
                      detected=True, confirmed=False, rejected=True, currency=currency))
    db.commit()
