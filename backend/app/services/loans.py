"""Loans and instalments: the one owner of the planned and the early part of every loan payment, of the debt left and
of the loan an ambiguous payment belongs to (docs/architecture/sources-of-truth.md, SoT-014).

A loan is an obligation of kind "credit" or "installment": its amount is the planned monthly payment, `debt_left_minor`
on `debt_left_on` is the debt the user typed on a day (the checkpoint), `principal_minor` the amount borrowed,
`interest_rate` the yearly rate. Payments are linked to it like to any obligation (services/matching).

Rules (tests/test_loans.py):
- the payments of a loan's month (matching.period_of) pay the planned amount first: a payment of about the planned
  amount (±5 %) anywhere in the month, then payments within matching.NEAR_DAYS of the due day, in date order; whatever
  is above the planned amount, and any payment far from the due day, is an early repayment (`extra`);
  planned + extra of a payment = the payment, in tenge at the rate of its day;
- a month is paid (matching.paid_by_month, the daily limit, the forecast) by the planned parts only: an early
  repayment on the 5th does not pay the instalment due on the 20th;
- debt-to-income (services/dti) counts the planned parts only; an early repayment is neither spending
  (services/analytics) nor income: it lowers the debt;
- the debt left = the checkpoint less what was paid after its day; an instalment (0 %) loses the whole payment, a
  credit with a rate loses the planned part less a month of interest on the debt, and the whole early part
  (`estimated`: the bank's schedule is not known exactly);
- a payment whose description fits the masks of several loans goes to the one whose planned amount it matches (±5 %),
  the nearest due day first; when it matches none, it is not linked and the user is asked once (`unassigned`); the
  pick is a manual link, which the masks never move."""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy.orm import Session

from app.models import Obligation, Transaction, User

LOAN_KINDS = ("credit", "installment")
AMOUNT_SHARE = 0.05  # a payment within 5 % of the planned amount is the planned payment


def is_loan(o: Obligation) -> bool:
    return o.kind in LOAN_KINDS


@dataclass
class Part:
    transaction_id: int
    obligation_id: int
    month: str  # the loan month the payment belongs to (matching.period_of)
    on: date
    paid: int  # tenge minor, positive
    planned: int = 0
    extra: int = 0


def due_minor(db: Session, user: User, o: Obligation, month: str) -> int:
    """The planned payment of a month in tenge: an override or a rule of the month, else the entered amount; 0 outside
    the loan's months."""
    from app.core.config import as_of
    from app.services import plan_money as pm
    from app.services import rules

    if not o.active_in(month):
        return 0
    c = rules.compute(db, user, "obligation", o.id, month, as_of(user), refs=False)
    return pm.ob_minor(db, o, month) if c is None or c.amount is None else int(c.amount * 100)


def fits(paid: int, due: int) -> bool:
    return due > 0 and abs(paid - due) <= due * AMOUNT_SHARE


def allocate(db: Session, user: User, paid=None) -> list[Part]:
    """Every live payment of a loan split into its planned and early parts (rules in the module doc)."""
    from app.domain.safe_to_spend import monthly_date
    from app.services import matching
    from app.services.accounts import tx_date

    links = matching.paid_links(db, user) if paid is None else paid
    groups: dict[tuple[int, str], list] = defaultdict(list)
    loans: dict[int, Obligation] = {}
    for p in links:
        if is_loan(p.obligation):
            loans[p.obligation.id] = p.obligation
            groups[(p.obligation.id, p.month)].append(p)
    out: list[Part] = []
    for (ob_id, month), ps in groups.items():
        o = loans[ob_id]
        due = due_minor(db, user, o, month)
        y, m = (int(x) for x in month.split("-"))
        due_day = monthly_date(y, m, o.day_of_month)
        parts = [Part(p.transaction.id, ob_id, month, tx_date(p.transaction), matching.kzt_minor(db, p.transaction) or 0)
                 for p in ps]
        near = {x.transaction_id for x in parts if abs((x.on - due_day).days) <= matching.NEAR_DAYS}
        whole = sorted((x for x in parts if fits(x.paid, due)), key=lambda x: (abs(x.paid - due), x.on, x.transaction_id))
        first = {x.transaction_id for x in whole[:1]}
        order = whole[:1] + sorted((x for x in parts if x.transaction_id in near - first),
                                   key=lambda x: (x.on, x.transaction_id))
        left = due
        for x in order:
            x.planned = min(x.paid, left)
            left -= x.planned
        for x in parts:
            x.extra = x.paid - x.planned
        out.extend(parts)
    return out


def extra_by_tx(db: Session, user: User) -> dict[int, int]:
    """Transaction id -> its early repayment part in tenge minor (only those with one)."""
    return {p.transaction_id: p.extra for p in allocate(db, user) if p.extra}


def planned_by_month(parts: list[Part]) -> dict[int, dict[str, int]]:
    out: dict[int, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for p in parts:
        out[p.obligation_id][p.month] += p.planned
    return out


# ---- which loan a payment belongs to

TIE_DAYS = 3  # two fitting loans whose due days are this close are not told apart by the day


def choose(db: Session, user: User, t: Transaction, obligations: list[Obligation]) -> Obligation | None:
    """The loan of a payment that fits the masks of several loans: the one whose planned amount it matches (±5 %),
    the nearest due day first; None when it matches none or when two fit alike (the user is asked)."""
    from app.domain.safe_to_spend import monthly_date
    from app.services import matching
    from app.services.accounts import tx_date

    paid = matching.kzt_minor(db, t)
    if paid is None:
        return None
    on = tx_date(t)
    hits = []
    for o in obligations:
        month = matching.period_of(o.day_of_month, on)
        if fits(paid, due_minor(db, user, o, month)):
            y, m = (int(x) for x in month.split("-"))
            hits.append((abs((monthly_date(y, m, o.day_of_month) - on).days), o.id, o))
    if not hits:
        return None
    hits.sort(key=lambda h: (h[0], h[1]))
    if len(hits) > 1 and hits[1][0] - hits[0][0] <= TIE_DAYS:
        return None  # two loans fit the amount and the day alike: a guess would put the payment on the wrong debt
    return hits[0][2]


@dataclass
class Unassigned:
    transaction: Transaction
    loans: list[Obligation]


def unassigned(db: Session, user: User) -> list[Unassigned]:
    """Payments that fit the masks of several loans and match none of their planned amounts: the user picks the loan."""
    from app.services import matching

    _wanted, ambiguous = matching.resolve(db, user)
    obs = {o.id: o for o in db.query(Obligation).filter(Obligation.user_id == user.id)}
    return [Unassigned(t, [obs[i] for i in ids]) for t, ids in ambiguous]


# ---- the debt left

@dataclass
class Balance:
    value: int | None  # tenge minor; None when no checkpoint was typed
    checkpoint: int | None  # the typed debt in tenge minor
    checkpoint_on: date | None
    planned_paid: int = 0  # since the checkpoint
    extra_paid: int = 0  # since the checkpoint
    interest: int = 0  # estimated interest added since the checkpoint
    estimated: bool = False  # interest was estimated from the rate
    payments: list[Part] = field(default_factory=list)


def balance(db: Session, user: User, o: Obligation, parts: list[Part] | None = None) -> Balance:
    """The debt left now (rules in the module doc)."""
    from app.services import plan_money as pm

    start = pm.debt_typed_minor(db, o)
    if start is None:
        return Balance(None, None, None)
    since = o.debt_left_on
    mine = sorted((p for p in (allocate(db, user) if parts is None else parts)
                   if p.obligation_id == o.id and (since is None or p.on > since)), key=lambda p: (p.on, p.transaction_id))
    rate = (o.interest_rate or 0) / 100 / 12 if o.kind == "credit" else 0.0
    b = Balance(start, start, since, payments=mine, estimated=rate > 0)
    left = start
    for p in mine:
        interest = round(left * rate) if p.planned else 0
        b.interest += interest
        left = max(0, left - max(0, p.planned - interest) - p.extra)
        b.planned_paid += p.planned
        b.extra_paid += p.extra
    b.value = left
    return b


def months_to_close(left: int, payment: int, rate_pct: float | None) -> int | None:
    """Months of planned payments to repay `left`; None when the payment does not even cover the interest."""
    if left <= 0:
        return 0
    if payment <= 0:
        return None
    i = (rate_pct or 0) / 100 / 12
    if i <= 0:
        return math.ceil(left / payment)
    if payment <= left * i:
        return None
    return math.ceil(-math.log(1 - i * left / payment) / math.log(1 + i))


@dataclass
class Prepay:
    """What an early repayment does to a loan (all tenge minor; months counted from the repayment's month)."""
    left_at: int  # the debt on the day of the repayment, after the planned payments before it
    paid: int  # the part of the amount that goes to the debt (never more than the debt)
    payment_before: int
    payment_after: int  # the new planned payment ("payment" mode; the same in "term" mode, 0 when it closes the loan)
    months_before: int | None  # planned payments left without the repayment (None: the payment does not cover interest)
    months_after: int | None
    interest_before: int  # interest still to pay without the repayment (0 for an instalment)
    interest_after: int


def _interest(left: int, payment: int, i: float, months: int | None) -> int:
    """Interest of the remaining schedule: month by month, a month of interest on the debt, the payment lowers it."""
    if not i or months is None:
        return 0
    total = 0
    for _ in range(months):
        if left <= 0:
            break
        r = round(left * i)
        total += r
        left = max(0, left - max(0, payment - r))
    return total


def annuity(left: int, months: int, rate_pct: float | None) -> int:
    """The planned payment that repays `left` in `months` (an instalment or a loan without a rate: equal parts)."""
    if left <= 0 or months <= 0:
        return 0
    i = (rate_pct or 0) / 100 / 12
    if i <= 0:
        return math.ceil(left / months)
    return math.ceil(left * i / (1 - (1 + i) ** -months))


def prepay(left: int, payment: int, rate_pct: float | None, months_until: int, amount: int, mode: str) -> Prepay:
    """An early repayment of `amount` after `months_until` more planned payments (the rules of `balance`): the debt
    then, the schedule without and with it. "term" keeps the payment and shortens the loan, "payment" keeps the
    months and lowers the payment. The one place these numbers are computed (SoT-014, SoT-018)."""
    i = (rate_pct or 0) / 100 / 12
    at = left
    for _ in range(max(0, months_until)):
        if at <= 0:
            break
        at = max(0, at - max(0, payment - round(at * i)))
    before = months_to_close(at, payment, rate_pct)
    paid = min(max(0, amount), at)
    rest = at - paid
    if mode == "payment" and before:
        new_pay = annuity(rest, before, rate_pct)
        after = 0 if rest == 0 else before
    else:
        new_pay = payment if rest > 0 else 0
        after = months_to_close(rest, payment, rate_pct)
    return Prepay(at, paid, payment, new_pay, before, after, _interest(at, payment, i, before),
                  _interest(rest, new_pay, i, after))


@dataclass
class Row:
    n: int
    on: date
    payment: int
    interest: int
    principal: int
    left: int


def schedule(left: int, payment: int, rate_pct: float | None, first: date, day: int, limit: int = 600) -> list[Row]:
    """The planned payments from the month of `first` on, the rules of `balance` (an instalment: equal parts; a credit:
    a month of interest on the debt, the rest lowers it). Empty when the payment does not cover the interest. An
    estimate: the bank's own schedule is not known."""
    from calendar import monthrange

    i = (rate_pct or 0) / 100 / 12
    if left <= 0 or payment <= 0 or (i > 0 and payment <= left * i):
        return []
    rows: list[Row] = []
    y, m = first.year, first.month
    while left > 0 and len(rows) < limit:
        interest = round(left * i)
        pay = min(payment, left + interest)
        principal = pay - interest
        left -= principal
        rows.append(Row(len(rows) + 1, date(y, m, min(day, monthrange(y, m)[1])), pay, interest, principal, left))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return rows


def late_example(payment: int, fee: int | None, rate_day: float | None, days: int = 10) -> int | None:
    """The cost of `days` of delay: the fixed fine plus the daily penalty on the payment; None when neither is stated."""
    if fee is None and rate_day is None:
        return None
    return (fee or 0) + round(payment * (rate_day or 0) / 100 * days)


def backfill_checkpoints(db: Session) -> int:
    """Debts typed before the checkpoint day existed count from the upgrade on: payments before it were already in the
    number the user typed (or not; nothing tells), payments after it lower the debt. Idempotent; commits."""
    from app.core.config import as_of

    rows = db.query(Obligation).filter(Obligation.debt_left_minor.is_not(None), Obligation.debt_left_on.is_(None)).all()
    users = {u.id: u for u in db.query(User).filter(User.id.in_({o.user_id for o in rows}))} if rows else {}
    for o in rows:
        o.debt_left_on = as_of(users.get(o.user_id))
    db.commit()
    return len(rows)
