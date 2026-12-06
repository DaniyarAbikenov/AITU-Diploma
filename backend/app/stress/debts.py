"""Debt payoff plans: «лавина» (highest interest first) and «снежный ком» (smallest balance first). Pure, minor units.

Every month each open debt gets interest (rate ÷ 12; an unknown rate counts as 0 and the debt is marked), then its own
payment. The money left from the total of all payments (the payments of closed debts included) plus the extra amount goes
to the priority debt. «minimum» is the baseline: every debt paid by its own payment only, nothing rolled over.
"""
from dataclasses import dataclass

MAX_MONTHS = 600


@dataclass(frozen=True)
class Debt:
    id: str
    name: str
    balance_minor: int
    payment_minor: int
    rate_pct: float | None  # yearly; None = the user has not typed it
    estimated: bool = False  # balance taken as payment × months left, not typed


@dataclass
class DebtResult:
    id: str
    closed_month: int | None  # months from now until the balance is 0; None: not within MAX_MONTHS
    interest_minor: int
    paid_minor: int


@dataclass
class Plan:
    strategy: str
    months: int | None  # until all debts are closed
    interest_minor: int
    paid_minor: int
    debts: list[DebtResult]
    never: list[str]  # debts still open after MAX_MONTHS: the payment does not cover the interest


def order(debts: list[Debt], strategy: str) -> list[Debt]:
    if strategy == "avalanche":
        return sorted(debts, key=lambda d: (-(d.rate_pct or 0.0), d.balance_minor, d.id))
    if strategy == "snowball":
        return sorted(debts, key=lambda d: (d.balance_minor, -(d.rate_pct or 0.0), d.id))
    return list(debts)


def simulate(debts: list[Debt], strategy: str, extra_minor: int = 0) -> Plan:
    bal = {d.id: d.balance_minor for d in debts}
    res = {d.id: DebtResult(d.id, None if d.balance_minor > 0 else 0, 0, 0) for d in debts}
    prio = order(debts, strategy)
    budget = sum(d.payment_minor for d in debts) + extra_minor
    roll = strategy != "minimum"  # the extra amount only works together with the rollover
    month = 0
    while any(bal[d.id] > 0 for d in debts) and month < MAX_MONTHS:
        month += 1
        for d in debts:
            if bal[d.id] > 0 and d.rate_pct:
                i = round(bal[d.id] * d.rate_pct / 1200)
                bal[d.id] += i
                res[d.id].interest_minor += i
        left = budget if roll else 0
        for d in debts:
            if bal[d.id] <= 0:
                continue
            pay = min(d.payment_minor, bal[d.id])
            bal[d.id] -= pay
            res[d.id].paid_minor += pay
            left -= pay
        if roll:
            for d in prio:
                if left <= 0:
                    break
                if bal[d.id] > 0:
                    pay = min(left, bal[d.id])
                    bal[d.id] -= pay
                    res[d.id].paid_minor += pay
                    left -= pay
        for d in debts:
            if bal[d.id] <= 0 and res[d.id].closed_month is None:
                res[d.id].closed_month = month
    open_ = [d.id for d in debts if bal[d.id] > 0]
    return Plan(strategy, None if open_ else month, sum(r.interest_minor for r in res.values()),
                sum(r.paid_minor for r in res.values()), [res[d.id] for d in debts], open_)
