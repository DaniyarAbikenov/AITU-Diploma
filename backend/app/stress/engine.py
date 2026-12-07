"""Month-by-month money model for the stress module. Pure: no database, integer minor units (tiyn).

Month 1 is the current month. Money from a sold asset arrives at the start of month `ceil(days / 30) + 1`. In a month the
money in hand changes by income − (essential expenses + one-off items); the first month it would go below zero is the
cash gap, and the answer is given in months with a fraction (the gap in month 5 after 4 whole months of money = 4.x).
"""
import math
import random
import zlib
from dataclasses import dataclass, field
from statistics import median

# the reference may say realty or car; the property entity says property and vehicle
ASSET_TYPES = {"realty": "property", "car": "vehicle"}


@dataclass(frozen=True)
class SaleItem:
    """One asset on its way to cash."""
    id: int
    kind: str
    value_minor: int
    encumbrance_minor: int
    discount_pct: float
    commission_pct: float
    days: float

    @property
    def arrival_month(self) -> int:
        return math.ceil(self.days / 30) + 1

    def net_minor(self, value_factor: float = 1.0) -> int:
        """What reaches the hand: price after the discount and the commission, less what is owed against it."""
        price = self.value_minor * max(0.0, value_factor) * (1 - self.discount_pct / 100) * (1 - self.commission_pct / 100)
        return max(0, round(price) - self.encumbrance_minor)


@dataclass(frozen=True)
class Effect:
    """One part of a scenario with the amount already drawn (see app/stress/config.py for the meaning of amount).

    `currency` is the currency the amount is paid in: it is in tenge at today's rate and follows an `fx` effect of that
    currency. An `fx` effect changes the rate of `currency` by the fraction `amount` (0.1 = +10%); `pass_through` is
    the share of everyday spending in tenge that follows the rate."""
    target: str
    change: str
    amount: float
    period: str = "month"
    duration: int | None = None
    delay: int = 0
    asset_type: str | None = None
    currency: str = "KZT"
    pass_through: float = 0.0

    def active(self, m: int) -> bool:
        if self.period == "once":
            return m == self.delay + 1
        return m > self.delay and (self.duration is None or m <= self.delay + self.duration)


@dataclass
class Plan:
    cash_minor: int
    income_minor: int  # a month
    expense_minor: int  # a month, debt payments included
    debt_minor: int = 0  # the part of expenses that is payments on credits and installments
    assets: list[SaleItem] = field(default_factory=list)
    income_by_month: dict[int, int] = field(default_factory=dict)  # one-off planned incomes: month (1 = this one) → minor
    # payments that start or end inside the horizon: change against `expense_minor` / `debt_minor` by month
    expense_delta: dict[int, int] = field(default_factory=dict)
    debt_delta: dict[int, int] = field(default_factory=dict)
    # the net foreign-currency position, in tenge at today's rate (see app/services/fx_position.py)
    fx_income_share: dict[str, float] = field(default_factory=dict)  # currency → its share of the monthly income
    fx_expense: dict[str, int] = field(default_factory=dict)  # currency → payments a month in it (debt included)
    fx_debt: dict[str, int] = field(default_factory=dict)  # currency → the loan payments among them
    fx_cash: dict[str, int] = field(default_factory=dict)  # currency → spendable money held in it
    living_minor: int = 0  # everyday spending in tenge a month: its prices follow the rate by `pass_through`


@dataclass
class Run:
    gap_month: float | None  # months from now until the money is out; None: not within the horizon
    min_cash_minor: int
    end_cash_minor: int


def rate_factors(effects: list[Effect], m: int) -> dict[str, float]:
    """What a foreign currency is worth in month m relative to today, for the currencies an `fx` effect touches."""
    out: dict[str, float] = {}
    for e in effects:
        if e.target == "fx" and e.active(m):
            out[e.currency] = out.get(e.currency, 1.0) * (1 + e.amount)
    return out


def month_flows(plan: Plan, effects: list[Effect], m: int, income: float | None = None) -> tuple[float, float, float]:
    """(income, spending, one-off spending) of month m under the effects, in minor units of tenge.

    Order, so that scenarios can be combined: the foreign part of the base follows the rate; shares and removals apply
    to the base (and not to what other effects add); amounts that effects add come last, each at the rate of its
    currency. A price rise (`scale` of spending) does not touch payments on credits and installments: they are fixed."""
    f = rate_factors(effects, m)
    inc = float(plan.income_minor + plan.income_by_month.get(m, 0)) if income is None else income
    inc += sum(plan.income_minor * sh * (f.get(c, 1.0) - 1) for c, sh in plan.fx_income_share.items())
    debt = float(plan.debt_minor + plan.debt_delta.get(m, 0)) + sum(v * (f.get(c, 1.0) - 1) for c, v in plan.fx_debt.items())
    exp = float(plan.expense_minor + plan.expense_delta.get(m, 0)) + sum(v * (f.get(c, 1.0) - 1) for c, v in plan.fx_expense.items())
    for e in effects:  # tenge everyday spending that follows the rate
        if e.target == "fx" and e.active(m) and e.pass_through:
            exp += plan.living_minor * e.pass_through * e.amount
    inc_k, exp_k, debt_k = 1.0, 1.0, 1.0
    inc_add, exp_add, one = 0.0, 0.0, 0.0
    for e in effects:
        if e.target in ("asset", "fx") or not e.active(m):
            continue
        k = f.get(e.currency, 1.0)
        if e.target == "income":
            if e.change == "add":
                inc_add += e.amount * k
            elif e.change == "remove":
                inc_k *= 1 - e.amount
            else:
                inc_k *= 1 + e.amount
        elif e.target == "expense":
            if e.change == "add":
                if e.period == "once":
                    one += e.amount * k
                else:
                    exp_add += e.amount * k
            elif e.change == "remove":
                exp_k *= 1 - e.amount
            else:
                exp_k *= 1 + e.amount
        elif e.target == "debt":
            if e.change == "add":
                if e.period == "once":
                    one += e.amount * k
                else:
                    exp_add += e.amount * k
            elif e.change == "remove":
                debt_k *= 1 - e.amount
            else:
                debt_k *= 1 + e.amount
    core = max(0.0, exp - debt)  # spending without loan payments: the base of a price rise
    out = core * exp_k + debt * debt_k + exp_add
    return inc * inc_k + inc_add, out, one


def run(plan: Plan, effects: list[Effect], months: int) -> Run:
    cash = plan.cash_minor
    low = cash
    prev: dict[str, float] = {}
    for m in range(1, months + 1):
        inc, exp, one = month_flows(plan, effects, m)
        f = rate_factors(effects, m)
        # money held in a foreign currency is worth the new rate from the month the rate moves
        reval = sum(v * (f.get(c, 1.0) - prev.get(c, 1.0)) for c, v in plan.fx_cash.items())
        prev = f
        arrivals = 0
        for a in plan.assets:
            if a.arrival_month == m:
                arrivals += a.net_minor(_asset_factor(a, effects, m))
        start = cash + arrivals + reval
        out = exp + one - inc
        if start - out < 0:
            frac = 0.0 if start <= 0 or out <= 0 else start / out
            return Run((m - 1) + frac, min(low, round(start - out)), round(start - out))
        cash = round(start - out)
        low = min(low, cash)
    return Run(None, low, cash)


def series(plan: Plan, effects: list[Effect], months: int) -> list[int]:
    """Money in hand now and at the end of each month. Unlike `run` it goes on below zero (the size of the shortfall);
    sales of assets come from the effects, not from `plan.assets`."""
    cash, out, prev = plan.cash_minor, [plan.cash_minor], {}
    for m in range(1, months + 1):
        inc, exp, one = month_flows(plan, effects, m)
        f = rate_factors(effects, m)
        cash += round(sum(v * (f.get(c, 1.0) - prev.get(c, 1.0)) for c, v in plan.fx_cash.items()) + inc - exp - one)
        prev = f
        out.append(cash)
    return out


def _asset_factor(a: SaleItem, effects: list[Effect], arrival: int) -> float:
    """Value of an asset at the moment of sale after the scenario's shocks that happened before it."""
    f = 1.0
    for e in effects:
        if e.target != "asset" or (ASSET_TYPES.get(e.asset_type, e.asset_type) not in (None, "any", a.kind)) or e.delay + 1 > arrival:
            continue
        f *= (1 - e.amount) if e.change == "remove" else (1 + e.amount)
    return f


def cushion_months(cash_minor: int, expense_minor: int, assets: list[SaleItem], cap: int) -> float | None:
    """How many months the user lives with no income at all. None when expenses are unknown or not positive."""
    if expense_minor <= 0:
        return None
    r = run(Plan(cash_minor, 0, expense_minor, 0, assets), [], cap)
    return float(cap) if r.gap_month is None else r.gap_month


def draw(effects: list[dict], rng: random.Random | None) -> list[Effect]:
    """Fixes the amount of every effect: a random point of [min, max], or the middle when no generator is given.
    `add` amounts come in tenge and leave in minor units."""
    out = []
    for e in effects:
        lo, hi = float(e["amount_min"]), float(e["amount_max"])
        amount = (lo + hi) / 2 if rng is None else rng.uniform(lo, hi)
        if e["change"] == "add":
            amount *= 100  # the catalogue speaks tenge, the model works in tiyn; shares and fractions stay as they are
        if e["target"] == "fx":
            out.append(Effect("fx", "scale", amount, e.get("period", "month"), e.get("duration_months"),
                              int(e.get("start_delay_months", 0)), None, e.get("currency", "USD"), float(e.get("pass_through", 0.0))))
            continue
        out.append(Effect(e["target"], e["change"], amount, e.get("period", "month"), e.get("duration_months"),
                          int(e.get("start_delay_months", 0)), e.get("asset_type"), e.get("currency", "KZT")))
    return out


def seed_for(user_id: int, key: str) -> int:
    return user_id * 100_003 + zlib.crc32(key.encode())


def gap_stats(plan_for_draw, effects: list[dict], months: int, draws: int, seed: int) -> dict:
    """Probability of a cash gap and the typical month of it over draws of the amounts and of the income inside its
    range. `plan_for_draw(rng)` returns the Plan of one draw."""
    rng_plan, rng_fx = random.Random(seed), random.Random(seed + 1)  # the same incomes with and without the shock
    gaps: list[float | None] = []
    for _ in range(draws):
        plan = plan_for_draw(rng_plan)
        gaps.append(run(plan, draw(effects, rng_fx), months).gap_month)
    hit = [g for g in gaps if g is not None]
    # the median counts «no gap» as beyond the horizon
    med = median([g if g is not None else float("inf") for g in gaps]) if gaps else None
    return {"probability": len(hit) / draws if draws else 0.0, "medianMonth": None if med in (None, float("inf")) else med,
            "draws": draws}
