"""Debt-to-income (КДН): the one calculation and the one set of thresholds for the whole service
(docs/architecture/sources-of-truth.md, SoT-005, SoT-007, SoT-009).

The debt-to-income of a completed month is fact from the operations: loan and installment payments of the month
(the credit category, in tenge at the rate of each day; of a payment linked to a loan only its planned part,
services/loans, SoT-014) over the income earned in that month
(services/analytics.is_received_income). The debts screen (/obligations/dti-history, /obligations/dti-payments) and
the smart cards R081 and A004 read `months` / `month`, so a month shows one figure everywhere. A month is
"incomplete" when its income is below half of the cautious expected income (the lower bound of each confirmed payout,
FR-29). The resilience index keeps a planned debt load (planned payments over expected income): another number with
another name, but the same thresholds.

Thresholds: below 30 % of income the load is comfortable, from 50 % banks see a risk; in between it needs attention.
frontend/src/lib/finance.ts keeps a copy for the debt simulation until the screens read the level from the API
(plan step 8), and tests/test_sources_of_truth.py checks that the copy matches."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

OK_BELOW = 0.30  # comfortable below this share of income
RISK_FROM = 0.50  # a risk from this share of income
INCOMPLETE_SHARE = 0.5  # income below half of the cautious expected income: the month's statements are incomplete
CHECK_ABOVE = 1.0  # payments above all the income of the month: check the data before any advice


def level(ratio: float) -> str:
    """"ok", "warn" or "risk" for a debt-to-income ratio (a share of income, 0.3 = 30 %)."""
    return "ok" if ratio < OK_BELOW else "warn" if ratio < RISK_FROM else "risk"


@dataclass
class Payment:
    id: int
    on: date
    amount: int  # minor units of tenge, positive
    merchant: str


@dataclass
class Month:
    key: str
    income: int = 0  # earned income of the month, minor units of tenge
    debt: int = 0  # loan and installment payments of the month, minor units of tenge (planned parts only)
    extra: int = 0  # early repayments of the month: they lower the debt, not the ability to pay (SoT-014)
    expected: int | None = None  # cautious expected monthly income; None when no payout is confirmed
    payments: list[Payment] = field(default_factory=list)

    @property
    def has_data(self) -> bool:
        return bool(self.income or self.debt)

    @property
    def status(self) -> str:
        """"no_income", "incomplete_income", "check" (payments above the income) or "ok"."""
        if self.income <= 0:
            return "no_income"
        if self.expected and self.income < INCOMPLETE_SHARE * self.expected:
            return "incomplete_income"
        return "check" if self.debt / self.income > CHECK_ABOVE else "ok"

    @property
    def ratio(self) -> float | None:
        """The debt-to-income of the month, None while the income is missing or incomplete (no ratio from an almost
        zero denominator). Above 100 % it is still given, with the status "check"."""
        return round(self.debt / self.income, 3) if self.status in ("ok", "check") else None


def expected_minor(db: Session, user) -> int | None:
    """Cautious expected monthly income: the lower bound of each confirmed payout (FR-29), None when none."""
    from app.core.config import as_of
    from app.models import IncomeSource
    from app.services import plan_money as pm

    inc = db.scalars(select(IncomeSource).where(IncomeSource.user_id == user.id, IncomeSource.confirmed.is_(True),
                                                IncomeSource.rejected.is_(False))).all()
    month = as_of(user).isoformat()[:7]
    inc = [i for i in inc if i.pays_in(month)]
    return sum(pm.inc_low(db, i, month) for i in inc) if inc else None


def months(db: Session, user, keys: list[str]) -> dict[str, Month]:
    """Debt-to-income of the months (keys "YYYY-MM"), from the operations of each month."""
    from app.models import Transaction
    from app.services import analytics, fx, loans
    from app.services.accounts import eff_amount, eff_date, is_cashflow
    from app.services.ledger import add_months, month_key

    out = {k: Month(k) for k in keys}
    if not keys:
        return out
    split = {p.transaction_id: p for p in loans.allocate(db, user)}
    expected = expected_minor(db, user)
    for m in out.values():
        m.expected = expected
    first = date.fromisoformat(min(keys) + "-01")
    last = add_months(date.fromisoformat(max(keys) + "-01"), 1) - timedelta(days=1)
    rows = db.execute(select(Transaction.id, eff_date, eff_amount, Transaction.category_id, Transaction.merchant,
                             Transaction.user_kind, Transaction.currency)
                      .where(Transaction.user_id == user.id, is_cashflow(), eff_date >= first, eff_date <= last)
                      .order_by(eff_date, Transaction.id)).all()
    for tx_id, on, amount, cat, merchant, kind, currency in rows:
        m = out.get(month_key(on))
        v = fx.event_kzt(db, amount, currency, on)
        if m is None or v is None:  # an operation without any rate is not known in tenge: left out
            continue
        if analytics.is_received_income(kind, cat, v):
            m.income += v
        elif cat == "credit" and v < 0:
            part = split.get(tx_id)
            planned = -v if part is None else min(-v, part.planned)  # a payment of a loan: its planned part
            m.extra += -v - planned
            if planned:
                m.debt += planned
                m.payments.append(Payment(tx_id, on, planned, merchant or ""))
    return out


def month(db: Session, user, key: str) -> Month:
    return months(db, user, [key])[key]
