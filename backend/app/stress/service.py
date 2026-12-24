"""The stress module on a user's data: cushion in months, one-button scenarios, debt payoff plans, asset liquidity.

Everything is read from the same Snapshot the overview uses (cash from the same accounts, expenses from `essential`), so
the numbers agree with the screens and with the «Откуда это число» cards. Amounts out are in tenge (major units).
"""
import random
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import select

from app.core.money import to_major
from app.domain.income_model import CONFIRMED, Payout
from app.domain.months import add_months, month_key
from app.insights.snapshot import Snapshot
from app.models import Asset
from app.services import basis as basis_svc
from app.services import expected_income, fx_position
from app.stress import config, engine

MODEL = "stress-1"
LOAN_KINDS = ("credit", "installment")


def major(minor: float | None):
    return None if minor is None else to_major(round(minor))


# ---- inputs

def assets_of(s: Snapshot) -> list[Asset]:
    return list(s.db.scalars(select(Asset).where(Asset.user_id == s.user.id).order_by(Asset.id)))


def enc_minor(a: Asset) -> int:
    """What is still owed against the asset: the lien the user entered, 0 when it is not pledged."""
    return a.debt_minor if a.encumbered and a.debt_minor else 0


def liquidity_of(cfg: dict, kind: str) -> dict:
    return cfg["liquidity"].get(kind) or cfg["liquidity"]["other"]


def _mid(a: float, b: float) -> float:
    return (a + b) / 2


def sale_item(cfg: dict, a: Asset, rng: random.Random | None = None) -> engine.SaleItem:
    """An asset on its way to cash: the middle of the reference ranges, or a random point of them."""
    lq = liquidity_of(cfg, a.kind)
    pick = (lambda lo, hi: _mid(lo, hi)) if rng is None else rng.uniform
    return engine.SaleItem(a.id, a.kind, a.value_minor, enc_minor(a),
                           pick(lq["discountPctMin"], lq["discountPctMax"]), lq["commissionPct"],
                           pick(lq["daysToSellMin"], lq["daysToSellMax"]))


@dataclass
class Base:
    s: Snapshot
    cfg: dict
    cash_minor: int | None
    expense_minor: int | None
    debt_minor: int
    income_low: int | None
    income_high: int | None
    assets: list[Asset]
    missing: list[str]
    expected: list[Payout] = field(default_factory=list)  # income that is not confirmed, counted with a discount
    fx_rows: dict = field(default_factory=dict)  # the net foreign-currency position (services/fx_position.py)
    expense_delta: dict[int, int] = field(default_factory=dict)  # payments that start or end inside the horizon, by month
    debt_delta: dict[int, int] = field(default_factory=dict)

    def month_of(self, d: date) -> int:
        return (d.year - self.s.as_of.year) * 12 + d.month - self.s.as_of.month + 1

    def mean_income_minor(self) -> float:
        """The monthly income the plan counts on without a draw: confirmed in the middle of its range, the rest by probability."""
        inc = 0.0
        if self.income_low is not None:
            inc = _mid(self.income_low, self.income_high if self.income_high is not None else self.income_low)
        return inc + sum(p.expected * 100 for p in self.expected if p.monthly)

    def plan(self, rng: random.Random | None = None, income: bool = True, assets: bool = True) -> engine.Plan:
        """Confirmed income in full (within its range), expected income by probability: with no generator its expected
        value, with one a draw in which the source exists or not (see domain/income_model.py)."""
        inc, by_month = 0, {}
        if income and self.income_low is not None:
            hi = self.income_high if self.income_high is not None else self.income_low
            inc = round(_mid(self.income_low, hi)) if rng is None else round(rng.uniform(self.income_low, hi))
        for p in self.expected if income else ():
            lo, hi = p.lo * 100, p.hi * 100
            got = p.prob * _mid(lo, hi) if rng is None else rng.uniform(lo, hi) if rng.random() < p.prob else 0.0
            got += p.sure * 100
            if p.monthly:
                inc += round(got)
            elif (m := self.month_of(p.on)) >= 1:
                by_month[m] = by_month.get(m, 0) + round(got)
        mean = self.mean_income_minor()
        shares = {c: min(1.0, r.income / mean) for c, r in self.fx_rows.items() if r.income > 0 and mean > 0} if income else {}
        return engine.Plan(self.cash_minor or 0, inc, self.expense_minor or 0, self.debt_minor,
                           [sale_item(self.cfg, a, rng) for a in self.assets] if assets else [], by_month,
                           dict(self.expense_delta), dict(self.debt_delta), shares,
                           {c: r.payments for c, r in self.fx_rows.items() if r.payments},
                           {c: r.loan_payments for c, r in self.fx_rows.items() if r.loan_payments},
                           {c: r.cash for c, r in self.fx_rows.items() if r.cash}, self.s.living_minor or 0)


def base_of(s: Snapshot) -> Base:
    cfg = config.load(s.db)
    # the money of a gap, the same as the forecast and the index (Snapshot.gap_pool_minor, SoT-011): accounts for
    # goals are out, their money is already set aside
    cash = s.gap_pool_minor[0] if s.gap_pool_accounts else None
    if cash is not None:
        cash -= s.earmarked_on(s.gap_pool_accounts)  # set aside for a named payment: not a cushion (services/earmark.py)
    inc = basis_svc.income(s)
    debt = sum(s.obligation_month_minor(o, s.month) for o in s.obligations
               if o.confirmed and o.kind in LOAN_KINDS and o.active_in(s.month))
    exp = s.essential_minor
    missing = [m for m, bad in (("cash", cash is None), ("expenses", exp is None or exp <= 0)) if bad]
    expected = [p for p in expected_income.load(s.db, s.user, s.as_of, cfg["model"]["horizonMonths"] * 31)
                if p.status != CONFIRMED]
    b = Base(s, cfg, cash, exp, debt, inc["lowMinor"], inc["highMinor"], assets_of(s), missing, expected)
    b.fx_rows = fx_position.compute(s, expected)
    b.expense_delta, b.debt_delta = _payment_changes(s, cfg["model"]["horizonMonths"], debt)
    return b


def _payments_total(s: Snapshot, month: str) -> int:
    """Dated payments of a month (regular ones and a twelfth of the yearly ones): the part of expenses that starts and
    ends on dates. Everyday needs do not change from month to month."""
    return sum(x["amountMinor"] for x in basis_svc.essential(s, month).items if x["type"] in ("payment", "planned"))


def _loans_total(s: Snapshot, month: str) -> int:
    return sum(s.obligation_month_minor(o, month) for o in s.obligations if o.confirmed and o.kind in LOAN_KINDS and o.active_in(month))


def _payment_changes(s: Snapshot, months: int, debt_now: int) -> tuple[dict[int, int], dict[int, int]]:
    """How payments differ from this month's in each month of the horizon: a loan that ends, a rent that starts."""
    first = s.as_of.replace(day=1)
    base_pay = _payments_total(s, s.month)
    exp, debt = {}, {}
    for m in range(2, months + 1):
        key = month_key(add_months(first, m - 1))
        if (d := _payments_total(s, key) - base_pay):
            exp[m] = d
        if (d := _loans_total(s, key) - debt_now):
            debt[m] = d
    return exp, debt


def asset_row(cfg: dict, a: Asset, as_of: date) -> dict:
    lq = liquidity_of(cfg, a.kind)
    lo = engine.SaleItem(a.id, a.kind, a.value_minor, enc_minor(a), lq["discountPctMax"], lq["commissionPct"], lq["daysToSellMax"])
    hi = engine.SaleItem(a.id, a.kind, a.value_minor, enc_minor(a), lq["discountPctMin"], lq["commissionPct"], lq["daysToSellMin"])
    mid = sale_item(cfg, a)
    months_old = (as_of.year - a.valued_on.year) * 12 + as_of.month - a.valued_on.month
    return {
        "id": str(a.id), "kind": a.kind, "typeLabel": lq["label"], "name": a.name, "value": major(a.value_minor),
        "valuedOn": a.valued_on.isoformat(), "income": major(a.monthly_income_minor if a.produces_income else None),
        "encumbrance": major(enc_minor(a)),
        "stale": months_old >= cfg["model"]["staleValuationMonths"],
        "daysMin": lq["daysToSellMin"], "daysMax": lq["daysToSellMax"],
        "discountPctMin": lq["discountPctMin"], "discountPctMax": lq["discountPctMax"], "commissionPct": lq["commissionPct"],
        "priceLow": major(a.value_minor * (1 - lq["discountPctMax"] / 100)),
        "priceHigh": major(a.value_minor * (1 - lq["discountPctMin"] / 100)),
        "netLow": major(lo.net_minor()), "netHigh": major(hi.net_minor()), "net": major(mid.net_minor()),
        "arrivalMonth": mid.arrival_month,
    }


# ---- cushion

def cushion(s: Snapshot) -> dict:
    b = base_of(s)
    cap, target = b.cfg["model"]["cushionCapMonths"], b.cfg["model"]["targetMonths"]
    out = {"asOf": s.as_of.isoformat(), "missing": b.missing, "source": b.cfg["source"], "status": b.cfg["status"],
           "targetMonths": target, "capMonths": cap, "assets": [asset_row(b.cfg, a, s.as_of) for a in b.assets],
           "cash": major(b.cash_minor), "expenses": major(b.expense_minor), "monthsCash": None, "monthsWithAssets": None,
           "margin": None, "level": None, "cashOutMonth": None}
    if b.missing:
        return out
    mc = cushion_of(b, cap)
    mw = cushion_of(b, cap, assets=True)
    out.update(monthsCash=round(mc, 1), monthsWithAssets=round(mw, 1), margin=round(mw - target, 1),
               level="ok" if mw >= target else "warn" if mw >= target / 2 else "risk")
    return out


def cushion_of(b: Base, cap: int, assets: bool = False, effects: list | None = None, expense_minor: int | None = None,
               items: list | None = None) -> float:
    """Months the person lives with no income at all: payments that start or end on their dates, loan payments and
    foreign-currency payments are the same as in the scenarios. `items` replaces the assets that are sold."""
    plan = b.plan(income=False, assets=assets)
    if items is not None:
        plan.assets = items
    if expense_minor is not None:
        plan.expense_minor = expense_minor
    r = engine.run(plan, effects or [], cap)
    return float(cap) if r.gap_month is None else r.gap_month


# ---- scenarios


# ---- debts


# ---- assets: what to do with them (variants, not advice)

