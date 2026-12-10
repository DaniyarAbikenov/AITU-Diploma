"""Income and spending of a month: the one place the dashboard, the month comparison and the invariant tests read.

Rules (the financial invariants, tests/test_invariants.py):
- a move between the user's own accounts and a cancelled operation are neither income nor spending;
- the type the user set wins over the amount sign: an incoming amount marked "expense" is a refund and lowers the
  spending of its category, an outgoing amount marked as income lowers the income;
- an operation in another currency counts in tenge at the official rate of its day (the latest rate when history
  does not reach back); without any rate it is left out and counted in `unpriced`;
- spending by category always adds up to the total spending;
- an early repayment of a loan (the part of a payment above the planned one, services/loans) is neither spending nor
  income: it lowers the debt and is counted apart in `debt_extra` (SoT-014, the owner's choice of 2026-12-10)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Account, Transaction, User
from app.services import fx
from app.services.accounts import eff_amount, eff_date, is_cashflow
from app.services.ledger import month_key

INCOME_KINDS = {"income", "income_salary", "income_other", "income_interest"}


@dataclass
class MonthTotals:
    month: str
    income: int = 0  # minor units of tenge
    expense: int = 0
    by_category: dict[str, int] = field(default_factory=dict)  # spending only; adds up to `expense`
    unpriced: int = 0  # operations in a currency without any rate: left out
    debt_extra: int = 0  # early loan repayments: not spending


def is_income(user_kind: str | None, amount: int, savings_topup: bool = False) -> bool:
    if savings_topup:
        return False
    if user_kind in INCOME_KINDS:
        return True
    if user_kind in ("expense",):
        return False
    return amount > 0  # no type set, or a transfer to/from a person: by the sign


def spending(user_kind: str | None, amount: int, savings_topup: bool = False, extra: int = 0) -> int:
    """What the operation adds to spending, by the rule of `months`: its amount as a positive number for an expense, a
    negative one for a refund (an incoming amount marked "expense"), 0 for income; less its early loan repayment part
    (`extra`, from `debt_extra`). Amounts in tenge."""
    return 0 if is_income(user_kind, amount, savings_topup) else -amount - extra


def debt_extra(db: Session, user: User) -> dict[int, int]:
    """Transaction id -> its early loan repayment part in tenge minor (the owner is services/loans)."""
    from app.services import loans

    return loans.extra_by_tx(db, user)


def is_received_income(user_kind: str | None, category: str, amount: int) -> bool:
    """Income the user earned (debt-to-income, "income came this month"): an incoming operation of an income type the
    user set, or of the income category when no type is set. A refund or money from a person is not earned income."""
    if amount <= 0:
        return False
    return user_kind in INCOME_KINDS if user_kind else category == "income"


def received_income(db: Session, user: User, first: date, last: date) -> int:
    """Earned income of the days, in tenge at the rate of each operation's day (minor units)."""
    rows = db.execute(select(eff_date, eff_amount, Transaction.category_id, Transaction.user_kind, Transaction.currency)
                      .where(Transaction.user_id == user.id, is_cashflow(), eff_date >= first, eff_date <= last)).all()
    total = 0
    for on, amount, cat, kind, currency in rows:
        if is_received_income(kind, cat, amount):
            total += in_tenge(db, amount, currency, on) or 0
    return total


def in_tenge(db: Session, amount: int, currency: str | None, on: date) -> int | None:
    """An operation in tenge: the owner's rule for events (services/fx.event_kzt)."""
    return fx.event_kzt(db, amount, currency, on)


def months(db: Session, user: User, keys: set[str]) -> dict[str, MonthTotals]:
    out = {k: MonthTotals(k) for k in keys}
    rows = db.execute(select(eff_date, eff_amount, Transaction.category_id, Transaction.user_kind,
                             Transaction.savings_topup, Transaction.currency, Transaction.id)
                      .where(Transaction.user_id == user.id, is_cashflow())).all()
    extras = debt_extra(db, user)
    for on, amount, cat, kind, topup, currency, tx_id in rows:
        k = month_key(on)
        if k not in out:
            continue
        m = out[k]
        v = in_tenge(db, amount, currency, on)
        if v is None:
            m.unpriced += 1
            continue
        if is_income(kind, v, topup):
            m.income += v
        else:
            extra = extras.get(tx_id, 0)
            m.debt_extra += extra
            spent = spending(kind, v, topup, extra)
            m.expense += spent
            m.by_category[cat] = m.by_category.get(cat, 0) + spent
    return out


def month(db: Session, user: User, key: str) -> MonthTotals:
    return months(db, user, {key})[key]


@dataclass
class Totals:
    income: int = 0  # minor units of tenge, by the rules of `months`
    expense: int = 0
    own: int = 0  # money moved between the user's own accounts, counted once (the leg that left an account)
    unpriced: int = 0  # operations in a currency without any rate: left out
    debt_extra: int = 0  # early loan repayments: not spending


def totals(db: Session, user: User, first: date | None = None, last: date | None = None,
           account_id: int | None = None, bank: str | None = None) -> Totals:
    """Income, spending and own moves of the operations a list shows (days, account, bank): the screens read these
    figures instead of adding up the rows themselves (docs/architecture/sources-of-truth.md, step 8)."""
    stmt = select(eff_date, eff_amount, Transaction.user_kind, Transaction.savings_topup, Transaction.currency,
                  is_cashflow(), Transaction.id).where(Transaction.user_id == user.id, Transaction.voided.is_(False))
    if bank:
        stmt = stmt.join(Account, Account.id == Transaction.account_id).where(Account.bank == bank)
    if account_id is not None:
        stmt = stmt.where(Transaction.account_id == account_id)
    if first:
        stmt = stmt.where(eff_date >= first)
    if last:
        stmt = stmt.where(eff_date <= last)
    out = Totals()
    extras = debt_extra(db, user)
    for on, amount, kind, topup, currency, cashflow, tx_id in db.execute(stmt).all():
        v = in_tenge(db, amount, currency, on)
        if not cashflow:  # an own move: one transfer has two legs, the money that left an account is counted once
            if v is not None and v < 0:
                out.own -= v
            continue
        if v is None:
            out.unpriced += 1
        elif is_income(kind, v, topup):
            out.income += v
        else:
            extra = extras.get(tx_id, 0)
            out.debt_extra += extra
            out.expense += spending(kind, v, topup, extra)
    return out
