"""Loads a user's data into a plain, DB-free Context that the forecasting engines work on."""
import calendar
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.catalog import FIXED_CATEGORIES
from app.core.config import as_of as app_today
from app.engine import spend_models
from app.engine.income_model import Payout, monthly_payout
from app.models import MacroSeries, Obligation, PlannedSettlement, Transaction, User
from app.services import categories, fx
from app.services.accounts import eff_amount, eff_date, is_cashflow

WINDOW_DAYS = 90
MIN_SPEND_DAYS = 14  # fewer days with everyday spending say too little to compare the stated needs with
# categories left out of everyday spending -> the kinds of obligation that stand for them in the forecast
FIXED_KINDS = {"credit": ("credit", "installment"), "housing": ("rent", "utility")}
FIXED_MONTHS = 3  # full calendar months the usual payment is read from
# payments outside the plan leave on the day the history shows instead of evenly (backtest: evaluation/results, task 6)
DATED_EXTRAS = True


@dataclass
class Ob:
    name: str
    kind: str
    amount: float  # tenge
    day: int
    ends_at: str | None = None
    left: dict[str, float] = field(default_factory=dict)  # months with linked payments: what is still to be paid
    currency: str = "KZT"  # the amounts are already in tenge at today's rate; the currency tells what a rate move changes
    confirmed: bool = True  # a payment found in the statements and not confirmed yet still counts (SoT-011)
    id: int | None = None  # the obligation it comes from; None for one a "what if" adds (services/decisions)

    def due(self, month: str) -> float:
        return self.left.get(month, self.amount)


@dataclass
class Due:
    """One dated planned expense: a one-off item or one occurrence of a yearly one."""
    name: str
    on: date  # may be past: an unpaid item is still to be paid
    amount: float  # tenge at today's rate, what is left after the linked payments
    currency: str = "KZT"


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
    obligation: bool = False  # pays an obligation or a planned item, so it is not variable spending
    currency: str = "KZT"  # the amount is already in tenge (at the rate of its day); the currency tells what follows the rate
    merchant: str = ""  # the statement's description: recurring payments and one-off purchases are told by it
    kind: str | None = None  # the type the user set (Transaction.user_kind); None = decided by the sign and category
    topup: bool = False  # a savings top-up counted as spending by the user's rule
    extra: float = 0.0  # tenge: the early loan repayment part, not spending (services/loans)

    # what the operation is, by the one owner of the rules (services/analytics): the engines never decide it themselves
    @property
    def earned(self) -> bool:
        """Income the user earned (as for debt-to-income): an income type set by hand, else the income category."""
        from app.services import analytics

        return analytics.is_received_income(self.kind, self.category, self.amount)

    @property
    def spent(self) -> float:
        """What it adds to spending (tenge): positive for an expense, negative for a refund, 0 for income."""
        from app.services import analytics

        return analytics.spending(self.kind, self.amount, self.topup, self.extra)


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
    planned_daily: float | None = None  # the user's own everyday spending per day; when stated, the engines use it instead of history
    var_by_weekday: dict[int, np.ndarray] = field(default_factory=dict)
    var_by_category: dict[str, float] = field(default_factory=dict)  # tenge over the window, spending in tenge only
    var_foreign: float = 0.0  # tenge over the window, spending in a foreign currency (it follows the rate fully)
    fx_cash: float = 0.0  # tenge: spendable money on foreign-currency accounts (a part of `balance`)
    uncovered_fixed: float = 0.0  # tenge a month: loan and housing payments seen in the statement but not in the plan
    essential: float | None = None  # the user's monthly essential expenses (services/basis.py), None while unknown
    living: float | None = None  # the everyday part of them
    planned: list[Due] = field(default_factory=list)  # one-off and yearly expenses (incomes are in `payouts`)
    payouts: list[Payout] | None = None  # income the engines count on (confirmed in full, the rest discounted)
    spend_model: str = spend_models.DEFAULT  # the everyday-spending method (engine/spend_models.py)
    recurring: list = field(default_factory=list)  # regular payments outside the plan with their days (engine/recurring.py)
    macro: object | None = None  # published inflation and dollar rate for the spending methods (engine/external.py)
    index_payments: float = 0.0  # annual % the plan's payments (not loans) grow by in the forecast, 0 = off (task 5.3)
    index_income: float = 0.0  # the same for the income sources
    macro_used: object | None = None  # what the macro feed gave and what it left out (services/macro_feed.py)
    unpriced: int = 0  # operations in a currency without any rate: not in `txs` (unknown in tenge, not 0)
    calibrate: bool = True  # widen and centre the bands by the backtest's factors (engine/calibration.py)

    @property
    def income_payouts(self) -> list[Payout]:
        """Monthly sources and dated one-offs of the forecast. Without an explicit list the declared incomes count as confirmed."""
        if self.payouts is not None:
            return self.payouts
        return [monthly_payout(i.name, i.amount, i.day, True, False) for i in self.incomes]

    @property
    def fx_weight(self) -> float:
        """The share of variable spending in tenge whose price follows the exchange rate (expert estimate by category)."""
        total = sum(self.var_by_category.values())
        if total <= 0:
            return 0.0
        return sum(v * self.cat_fx.get(c, 0.0) for c, v in self.var_by_category.items()) / total

    @property
    def foreign_share(self) -> float:
        """The share of all variable spending that is paid in a foreign currency."""
        total = sum(self.var_by_category.values()) + self.var_foreign
        return self.var_foreign / total if total > 0 else 0.0

    @property
    def fx_follow(self) -> float:
        """The share of variable spending that moves with the rate: foreign money fully, tenge prices by category."""
        s = self.foreign_share
        return s + (1 - s) * self.fx_weight

    @property
    def fx_obligations(self) -> float:
        """Tenge a month of regular payments that are in a foreign currency."""
        return sum(o.amount for o in self.obligations if o.currency != "KZT")

    @property
    def fx_income(self) -> float:
        """Tenge a month: expected income of the sources paid in a foreign currency."""
        month = month_key(self.as_of)
        return sum(p.expected_in(month) for p in self.income_payouts if p.monthly and p.currency != "KZT")


def month_key(d: date) -> str:
    return f"{d.year}-{d.month:02d}"


def add_months(d: date, n: int) -> date:
    idx = d.year * 12 + d.month - 1 + n
    return date(idx // 12, idx % 12 + 1, 1)


def clamp_day(year: int, month: int, day: int) -> int:
    return min(day, calendar.monthrange(year, month)[1])


def build_context(db: Session, user: User, as_of: date, history_days: int = 400) -> Context:
    from app.insights.snapshot import Snapshot
    from app.services import matching

    snap = Snapshot(db, user, as_of)
    linked = {p.transaction.id for p in matching.paid_links(db, user)}
    linked |= set(db.scalars(select(PlannedSettlement.transaction_id).where(PlannedSettlement.user_id == user.id)))
    month = month_key(as_of)
    ahead = [month_key(add_months(as_of.replace(day=1), k)) for k in range(24)]

    def ob(o: Obligation) -> Ob:
        # the owner of a payment's months is the Snapshot (SoT-011): a rule or an override of the month, else the
        # entered amount in tenge; less what linked operations paid; 0 when marked paid. The same as the daily limit.
        amount = snap.obligation_month_minor(o, month) / 100 if o.active_in(month) else 0.0
        left = {m: v for m in ahead if (v := snap.obligation_due_minor(o, m) / 100) != amount}
        return Ob(o.name, o.kind, amount, o.day_of_month, o.ends_at, left, o.currency or "KZT", bool(o.confirmed), o.id)

    obligations = [ob(o) for o in snap.obligations]  # confirmed and found ones; rejected are out
    from app.services import expected_income

    payouts = expected_income.load(db, user, as_of, WINDOW_DAYS)
    incomes = [Inc(p.name, p.mid, p.day) for p in payouts if p.monthly]
    horizon_start = as_of - timedelta(days=history_days)
    rows = db.execute(
        select(eff_date, eff_amount, Transaction.category_id, Transaction.id, Transaction.currency, Transaction.merchant,
               Transaction.user_kind, Transaction.savings_topup).where(
            Transaction.user_id == user.id, is_cashflow(), eff_date >= horizon_start, eff_date <= as_of)
    ).all()
    # an operation in a currency without any rate is not known in tenge: left out and counted, never read as 0 ₸
    txs, unpriced = [], 0
    from app.services import analytics

    extras = analytics.debt_extra(db, user)
    for on, amount, cat, tx_id, currency, merchant, kind, topup in rows:
        v = fx.event_kzt(db, amount, currency, on)
        if v is None:
            unpriced += 1
        else:
            txs.append(Tx(on, v / 100, cat, tx_id in linked, currency, merchant or "", kind, bool(topup),
                          extras.get(tx_id, 0) / 100))
    cats = categories.rows(db, user.id)
    cpi = db.scalar(select(MacroSeries).where(MacroSeries.code == "cpi").order_by(MacroSeries.as_of.desc()))
    balance, fx_cash = snap.gap_pool_minor
    ctx = Context(
        as_of=as_of, balance=balance / 100, fx_cash=fx_cash / 100, obligations=obligations, incomes=incomes,
        txs=txs, cat_names=categories.names(db, user.id), cat_fx={c.id: c.fx_sensitivity for c in cats},
        cpi_now=cpi.value if cpi else 9.0, payouts=payouts, unpriced=unpriced,
    )
    from app.services import macro_feed

    macro, ctx.macro_used = macro_feed.prepare(db, as_of)
    if (u_pay := bool(getattr(user, "index_payments", False))) or getattr(user, "index_income", False):
        rate = ctx.macro_used.cpi if ctx.macro_used and ctx.macro_used.cpi_used else None  # fresh official figure only
        if rate is not None:
            ctx.index_payments, ctx.index_income = (rate if u_pay else 0.0), (rate if user.index_income else 0.0)
            ctx.macro_used.index_rate = rate
    if macro is not None:  # switched on and fresh: inflation and the dollar move the level of everyday spending
        ctx.macro, ctx.spend_model = macro, "ext_both"
    _fill_variable_spend(ctx)
    ctx.uncovered_fixed = uncovered_fixed(ctx)
    if DATED_EXTRAS:
        from app.engine import recurring

        ctx.recurring = recurring.outside_plan(ctx.txs, as_of, ctx.obligations, ctx.uncovered_fixed)
    ctx.planned = _planned_dues(snap)
    if snap.needs:
        stated = float(sum(snap.need_on(as_of + timedelta(days=i)) for i in range(1, 31)) / 30) / 100
        if stated > 0 or np.count_nonzero(ctx.var_all) < MIN_SPEND_DAYS:
            ctx.planned_daily = stated
    e = snap.essential
    if e.value_minor is not None:
        ctx.essential, ctx.living = e.value_minor / 100, e.living_minor / 100
    return ctx


def context_for(db: Session, user: User) -> Context:
    """The context of the user's today."""
    return build_context(db, user, app_today(user))


def _planned_dues(snap) -> list[Due]:
    """Planned expenses still to be paid, as the daily limit counts them: the current occurrence by what is left of it,
    later occurrences of a yearly item in full (a year or so ahead, more than any forecast looks)."""
    from app.models import Goal
    from app.services.planned import next_year

    until = snap.as_of + timedelta(days=400)
    # the money of a sinking fund on its own account lies outside the pool the forecast starts from (a goal's account is
    # not spendable), so the current occurrence is paid from it and takes from the pool only the rest
    covered: dict[int, int] = {}
    for f in snap.sinking_funds:
        g = snap.db.get(Goal, f.goal_id)
        if g is not None and g.account_id is not None:
            covered[f.planned_id] = f.saved_minor
    out = []
    for p in snap.planned:
        if p.direction != "expense":
            continue
        if (left := snap.planned_left_minor(p)) > 0:
            if (rest := left - covered.get(p.id, 0)) > 0:
                out.append(Due(p.name, p.due_on, rest / 100, p.currency))
        if p.repeat == "yearly":
            amount, on = snap.planned_amount_minor(p) / 100, next_year(p.due_on)
            while on <= until:
                if on > snap.as_of:
                    out.append(Due(p.name, on, amount, p.currency))
                on = next_year(on)
    return out


def _fill_variable_spend(ctx: Context) -> None:
    """Daily variable spending over the last WINDOW_DAYS complete days (obligations are modelled separately)."""
    start = ctx.as_of - timedelta(days=WINDOW_DAYS)
    first = min((t.on for t in ctx.txs), default=ctx.as_of)
    start = max(start, first)
    per_day: dict[date, float] = defaultdict(float)
    by_cat: dict[str, float] = defaultdict(float)
    foreign = 0.0
    for t in ctx.txs:
        if start <= t.on < ctx.as_of and t.amount < 0 and t.category not in FIXED_CATEGORIES and t.category != "savings" and not t.obligation:
            per_day[t.on] += -t.amount
            if t.currency == "KZT":
                by_cat[t.category] += -t.amount
            else:
                foreign += -t.amount
    days = [start + timedelta(days=i) for i in range((ctx.as_of - start).days)]
    values = np.array([per_day.get(d, 0.0) for d in days], dtype=float)
    ctx.var_all = values
    ctx.var_by_category = dict(by_cat)
    ctx.var_foreign = foreign
    for w in range(7):
        pool = np.array([v for d, v in zip(days, values, strict=True) if d.weekday() == w], dtype=float)
        ctx.var_by_weekday[w] = pool


def uncovered_fixed(ctx: Context) -> float:
    """Loans and housing are not part of everyday spending: the forecast takes them from the obligations. What the
    statement shows on top of those obligations would be lost, so it is added: per category, the median of the last
    full months minus the entered monthly amounts. A median of three drops a single early repayment."""
    cur = ctx.as_of.replace(day=1)
    first = min((t.on for t in ctx.txs), default=ctx.as_of)
    months = [month_key(m) for m in (add_months(cur, -k) for k in range(1, FIXED_MONTHS + 1)) if m >= first.replace(day=1)]
    if len(months) < 2:  # one month cannot tell a regular payment from a single one
        return 0.0
    now, ahead = month_key(cur), month_key(add_months(cur, 1))
    total = 0.0
    for category, kinds in FIXED_KINDS.items():
        paid = [sum(-t.amount for t in ctx.txs if t.amount < 0 and t.category == category and month_key(t.on) == m)
                for m in months]
        # `ahead`: a payment entered now but starting next month already stands for these operations
        planned = sum(max(o.due(now) if o.amount == 0 else o.amount, o.left.get(ahead, o.amount))
                      for o in ctx.obligations if o.kind in kinds and not (o.ends_at and now > o.ends_at))
        total += max(0.0, float(np.median(paid)) - planned)
    return total


def monthly_totals(ctx: Context, months: int) -> dict[str, dict[str, float]]:
    """Per completed month before as_of: {'2026-09': {'income': x, 'expense': y, 'debt': z}}. Income is earned income
    (services/analytics.received_income, as for debt-to-income), spending is the overview's (analytics.months: a refund
    lowers it), debt is the spending of the credit category."""
    cur = date(ctx.as_of.year, ctx.as_of.month, 1)
    out: dict[str, dict[str, float]] = {}
    for k in range(1, months + 1):
        out[month_key(add_months(cur, -k))] = {"income": 0.0, "expense": 0.0, "debt": 0.0}
    for t in ctx.txs:
        key = month_key(t.on)
        if key not in out:
            continue
        if t.earned:
            out[key]["income"] += t.amount
        elif spent := t.spent:
            out[key]["expense"] += spent
            if t.category == "credit":
                out[key]["debt"] += spent
    return out


def month_has_data(ctx: Context, key: str) -> bool:
    return any(month_key(t.on) == key for t in ctx.txs)
