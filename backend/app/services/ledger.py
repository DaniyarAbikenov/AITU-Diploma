"""Loads a user's data into a plain, DB-free Context that the forecasting engines work on."""
import calendar
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.catalog import FIXED_CATEGORIES
from app.engine.income_model import Payout, monthly_payout
from app.models import Account, MacroSeries, Obligation, Transaction, User
from app.services import categories
from app.services.accounts import eff_amount, eff_date, is_cashflow

WINDOW_DAYS = 90


@dataclass
class Ob:
    name: str
    kind: str
    amount: float  # tenge
    day: int
    ends_at: str | None = None
    left: dict[str, float] = field(default_factory=dict)  # months with linked payments: what is still to be paid

    def due(self, month: str) -> float:
        return self.left.get(month, self.amount)


@dataclass
class Inc:
    name: str
    amount: float
    day: int


@dataclass
class Tx:
    on: date
    amount: float  # tenge, negative = expense
    category: str
    obligation: bool = False  # pays an obligation, so it is not variable spending


@dataclass
class Context:
    as_of: date
    balance: float
    obligations: list[Ob]
    incomes: list[Inc]
    txs: list[Tx]
    cat_names: dict[str, str]
    cat_fx: dict[str, float]
    cpi_now: float = 9.0  # headline inflation, %, y/y
    var_all: np.ndarray = field(default_factory=lambda: np.zeros(0))
    var_by_weekday: dict[int, np.ndarray] = field(default_factory=dict)
    var_by_category: dict[str, float] = field(default_factory=dict)  # tenge over the window
    essential: float | None = None  # the user's monthly essential expenses (services/basis.py), None while unknown
    living: float | None = None  # the everyday part of them
    payouts: list[Payout] | None = None  # income the engines count on (confirmed in full, the rest discounted)

    @property
    def income_payouts(self) -> list[Payout]:
        """Monthly sources and dated one-offs of the forecast. Without an explicit list the declared incomes count as confirmed."""
        if self.payouts is not None:
            return self.payouts
        return [monthly_payout(i.name, i.amount, i.day, True, False) for i in self.incomes]

    @property
    def fx_weight(self) -> float:
        total = sum(self.var_by_category.values())
        if total <= 0:
            return 0.0
        return sum(v * self.cat_fx.get(c, 0.0) for c, v in self.var_by_category.items()) / total


def month_key(d: date) -> str:
    return f"{d.year}-{d.month:02d}"


def add_months(d: date, n: int) -> date:
    idx = d.year * 12 + d.month - 1 + n
    return date(idx // 12, idx % 12 + 1, 1)


def clamp_day(year: int, month: int, day: int) -> int:
    return min(day, calendar.monthrange(year, month)[1])


def build_context(db: Session, user: User, as_of: date) -> Context:
    from app.services import matching

    accounts = db.scalars(select(Account).where(Account.user_id == user.id)).all()
    paid = matching.paid_by_month(db, user)
    marked = matching.marked_months(db, user)
    linked = {p.transaction.id for p in matching.paid_links(db, user)}

    from app.services import rules

    def ob(o: Obligation) -> Ob:
        month = month_key(as_of)
        amount = _rule_amount(db, user, o, as_of) if o.active_in(month) else 0.0
        by_rule = rules.rule_for(db, user, "obligation", o.id, month) is not None

        def in_month(m: str) -> float:
            if not o.active_in(m):
                return 0.0
            return amount if by_rule and o.active_in(month) else o.amount_minor_in(m) / 100

        # months ahead whose amount differs: a change from a month, a payment that has not started yet
        left = {m: v for m in (month_key(add_months(as_of.replace(day=1), k)) for k in range(24))
                if (v := in_month(m)) != amount}
        left |= {m: matching.left_minor(round(in_month(m) * 100), v) / 100 for m, v in paid.get(o.id, {}).items()}
        left.update(dict.fromkeys(marked.get(o.id, ()), 0.0))
        return Ob(o.name, o.kind, amount, o.day_of_month, o.ends_at, left)

    obligations = [
        ob(o) for o in db.scalars(select(Obligation).where(Obligation.user_id == user.id, Obligation.rejected.is_(False)))
    ]
    from app.services import expected_income

    payouts = expected_income.load(db, user, as_of, WINDOW_DAYS)
    incomes = [Inc(p.name, p.mid, p.day) for p in payouts if p.monthly]
    horizon_start = as_of - timedelta(days=400)
    rows = db.execute(
        select(eff_date, eff_amount, Transaction.category_id, Transaction.id).where(
            Transaction.user_id == user.id, is_cashflow(), Transaction.currency == "KZT",
            eff_date >= horizon_start, eff_date <= as_of)
    ).all()
    txs = [Tx(r[0], r[1] / 100, r[2], r[3] in linked) for r in rows]
    cats = categories.rows(db, user.id)
    cpi = db.scalar(select(MacroSeries).where(MacroSeries.code == "cpi").order_by(MacroSeries.as_of.desc()))
    ctx = Context(
        as_of=as_of, balance=_balance_kzt(db, accounts) / 100, obligations=obligations, incomes=incomes,
        txs=txs, cat_names=categories.names(db, user.id), cat_fx={c.id: c.fx_sensitivity for c in cats},
        cpi_now=cpi.value if cpi else 9.0, payouts=payouts,
    )
    _fill_variable_spend(ctx)
    from app.insights.snapshot import Snapshot

    e = Snapshot(db, user, as_of).essential
    if e.value_minor is not None:
        ctx.essential, ctx.living = e.value_minor / 100, e.living_minor / 100
    return ctx


def _rule_amount(db: Session, user: User, o: Obligation, as_of: date) -> float:
    """Monthly amount for the engines: the rule's value this month when it can be computed, else the entered one."""
    from app.services import rules

    c = rules.compute(db, user, "obligation", o.id, month_key(as_of), as_of)
    return float(c.amount) if c is not None and c.amount is not None else o.amount_minor_in(month_key(as_of)) / 100


def _balance_kzt(db: Session, accounts: list[Account]) -> int:
    """All accounts in tenge: foreign-currency balances at the latest official rate (never summed unconverted)."""
    from app.services import fx
    from app.services.accounts import frozen_minor

    total = 0
    for a in accounts:
        if a.for_goals:  # money for goals is the user's, but not the pool the forecast spends from
            continue
        available = a.balance_minor - frozen_minor(a, a.balance_minor)  # frozen deposits are not spendable money
        kzt = fx.to_kzt_minor(available, fx.latest(db, a.currency))
        total += kzt or 0
    return total


def _fill_variable_spend(ctx: Context) -> None:
    """Daily variable spending over the last WINDOW_DAYS complete days (obligations are modelled separately)."""
    start = ctx.as_of - timedelta(days=WINDOW_DAYS)
    first = min((t.on for t in ctx.txs), default=ctx.as_of)
    start = max(start, first)
    per_day: dict[date, float] = defaultdict(float)
    by_cat: dict[str, float] = defaultdict(float)
    for t in ctx.txs:
        if start <= t.on < ctx.as_of and t.amount < 0 and t.category not in FIXED_CATEGORIES and t.category != "savings" and not t.obligation:
            per_day[t.on] += -t.amount
            by_cat[t.category] += -t.amount
    days = [start + timedelta(days=i) for i in range((ctx.as_of - start).days)]
    values = np.array([per_day.get(d, 0.0) for d in days], dtype=float)
    ctx.var_all = values
    ctx.var_by_category = dict(by_cat)
    for w in range(7):
        pool = np.array([v for d, v in zip(days, values, strict=True) if d.weekday() == w], dtype=float)
        ctx.var_by_weekday[w] = pool


def monthly_totals(ctx: Context, months: int) -> dict[str, dict[str, float]]:
    """Per completed month before as_of: {'2026-09': {'income': x, 'expense': y, 'debt': z}}."""
    cur = date(ctx.as_of.year, ctx.as_of.month, 1)
    out: dict[str, dict[str, float]] = {}
    for k in range(1, months + 1):
        out[month_key(add_months(cur, -k))] = {"income": 0.0, "expense": 0.0, "debt": 0.0}
    for t in ctx.txs:
        key = month_key(t.on)
        if key not in out:
            continue
        if t.amount > 0 and t.category == "income":
            out[key]["income"] += t.amount
        elif t.amount < 0:
            out[key]["expense"] += -t.amount
            if t.category == "credit":
                out[key]["debt"] += -t.amount
    return out


def month_has_data(ctx: Context, key: str) -> bool:
    return any(month_key(t.on) == key for t in ctx.txs)
