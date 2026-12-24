"""Synthetic lives of people in Kazakhstan with events and a known cash-gap label: an extension of `synthetic_life`
(the same engine, the same operations), not a second generator.

What it adds to `synthetic_life.generate`:
- profiles: employee, student, self-employed, pensioner, unemployed (loses the job), family; regions almaty, astana, south,
  mangistau, rk (the national average); the income of a person is drawn from a log-normal law around the regional median;
- the calendar of money: salary and advance with delays, pension, quarterly seasonality of spending, holidays (Nauryz,
  Kurban ait, New Year: in `calendar_features`), loan payments as a share of spending by region, an inflation shock;
- events: job loss (benefit 45% of the average income, 1-6 months), a big purchase, an illness, a missed loan payment;
- the label: a cash gap (the balance below zero at any day) within 30, 60 and 90 days of an origin date, to measure the
  Brier score and the calibration of the forecast.

All numbers are in `synthetic_kz.json` (one config, every item with its source or marked `assumption`). Deterministic:
the same arguments and seed give the same life on any computer. Nothing here comes from a real person.

Limits: `Life.truth` (expected spending, schedules) is that of the base life and does not see the events; the benefit and
the delays are in the operations. Prices follow `synthetic_life.CPI`."""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from pathlib import Path

import numpy as np

from app.domain.context import Tx
from app.parsers import synthetic_life as sl

CONFIG = json.loads((Path(__file__).with_name("synthetic_kz.json")).read_text(encoding="utf-8"))
REGIONS = tuple(CONFIG["regions"])
PROFILES = ("employee", "student", "selfemployed", "pensioner", "unemployed", "family")
EARNED = ("ТОО «Альфа»", "Оплата по договору")  # merchants of the income that a job loss or an illness takes away
SUBSISTENCE = 50_851  # tenge a month, 2026 (S11)

_PENSIONER = sl.Profile(
    "pensioner", 3_600, sl._shares(food=(0.42, 0.9, 0.6), health=(0.18, 0.15, 0.8), transport=(0.07, 0.4, 0.6),
                                   shopping=(0.10, 0.1, 0.9), cafe=(0.03, 0.15, 0.5), leisure=(0.03, 0.04, 0.7),
                                   transfers=(0.08, 0.1, 1.0), other=(0.04, 0.1, 0.8)),
    weekday=(1.0, 1.0, 0.95, 1.0, 1.05, 1.05, 0.95), payday_boost=1.2, drift_sd=0.05, oneoff_rate=1.0,
    income="pension", income_amount=round(CONFIG["pension"]["month_in_subsistence_min"] * SUBSISTENCE, -2),
    rent=0, utilities=24_000, installments=0.2, subscriptions=(), yearly=())
_BASE = {"employee": "salary", "student": "student", "selfemployed": "irregular", "unemployed": "salary", "family": "family"}


@dataclass
class Event:
    kind: str  # job_loss | big_purchase | illness | delinquency
    on: date
    params: dict = field(default_factory=dict)


@dataclass
class KZLife:
    life: sl.Life
    profile: str
    region: str
    income_month: float  # the drawn regular income, tenge a month at the start
    opening: float  # the balance on the first day
    events: list[Event]
    delays: list[tuple[date, int]]  # (planned day, days late) of each delayed salary

    @property
    def txs(self) -> list[Tx]:
        return self.life.txs


def quarter_multipliers() -> tuple[float, float, float, float]:
    v = CONFIG["quarter_expense"]["values"]
    mean = sum(v) / 4
    return tuple(round(x / mean, 4) for x in v)  # type: ignore[return-value]


def _income(rng, base: sl.Profile, region: dict) -> float:
    c = CONFIG["income"]
    if base.income == "pension":
        return round(base.income_amount * math.sqrt(region["income_mult"]), -2)
    if base.income == "stipend":
        return round(base.income_amount * region["income_mult"] ** 0.5, -2)
    amount = c["median_month"] * region["income_mult"] * math.exp(rng.normal(0, c["sigma"]))
    if base.name == "family":
        amount *= 1.6  # two earners
    return round(min(max(amount, c["min_month"]), c["median_month"] * c["max_mult"]), -2)


def _profile(rng, name: str, region_key: str, shock: float | None, start: date) -> tuple[sl.Profile, float]:
    region = CONFIG["regions"][region_key]
    base = _PENSIONER if name == "pensioner" else sl.PROFILES[_BASE[name]]
    income = _income(rng, base, region)
    f = income / base.income_amount
    level = base.level * f ** 0.7
    shares = dict(base.shares)
    if "food" in shares:  # the share of food follows the region (S1), the rest keeps its proportions
        sh, rate, sigma = shares["food"]
        shares["food"] = (sh * region["food_share"] / CONFIG["expense_structure"]["food"], rate, sigma)
        total = sum(v[0] for v in shares.values())
        shares = {k: (v[0] / total, v[1], v[2]) for k, v in shares.items()}
    loan = 0.0
    if name in ("employee", "selfemployed", "unemployed") and rng.random() < CONFIG["loans"]["has_loan_prob"]:
        loan = round(level * 30 * region["loan_share"] / 100 / CONFIG["loans"]["has_loan_prob"], -2)
    if base.rent and rng.random() >= CONFIG["housing"]["renter_prob"] and name != "family":
        base = replace(base, rent=0.0)
    cap = CONFIG["fixed_caps"]  # regular payments as shares of the income: nobody lives on rent and loans alone (the loan: DTI <= 0.5, S8)
    p = replace(base, name=name, level=level, shares=shares, income_amount=income,
                rent=round(min(base.rent * f ** 0.7, cap["rent"] * income), -2),
                utilities=round(min(base.utilities * f ** 0.4, cap["utilities"] * income), -2),
                loan=round(min(loan, cap["loan"] * income), -2), mortgage=round(min(base.mortgage * f, cap["mortgage"] * income), -2),
                installments=base.installments * min(1.0, f),
                quarter=quarter_multipliers(), pension_day=int(rng.integers(*CONFIG["pension"]["pay_day_range"])),
                shock=(start + timedelta(days=int(rng.integers(120, 600))), shock) if shock else None)
    # the person spends a share of the income (S1: 0.88 on average, people differ); the level is fitted to it in generate_kz
    sp = CONFIG["spending"]
    ratio = float(min(max(rng.normal(sp["spend_to_income_mean"], sp["spend_to_income_sd"]), sp["min"]), sp["max"]))
    p = replace(p, ratio=ratio)
    return p, income


def random_events(name: str, start: date, end: date, rng) -> list[Event]:
    """Events a life of this profile has by chance (rates: unemployment 4.6% a year, S2; the rest are assumptions)."""
    years = (end - start).days / 365
    ev = CONFIG["events"]

    def when():
        return start + timedelta(days=int(rng.integers(60, max(61, (end - start).days - 30))))

    out = []
    if name in ("employee", "family", "selfemployed") and rng.random() < 0.046 * years:
        out.append(Event("job_loss", when()))
    if name == "unemployed":
        out.append(Event("job_loss", start + timedelta(days=int(rng.integers(30, 300)))))
    for _ in range(rng.poisson(ev["big_purchase_per_year"] * years)):
        out.append(Event("big_purchase", when(), {"months": float(rng.uniform(*ev["big_purchase_months_of_income"])),
                                                  "installments": int(rng.choice(ev["big_purchase_installment_terms"]))}))
    for _ in range(rng.poisson(0.25 * years)):
        out.append(Event("illness", when(), {"months": float(rng.uniform(*ev["illness_cost_months_of_income"]))}))
    if name != "student" and rng.random() < 0.06 * years:
        out.append(Event("delinquency", when()))
    return sorted(out, key=lambda e: e.on)


def _monthly_income(txs: list[Tx], before: date) -> float:
    inc = [t for t in txs if t.category == "income" and before - timedelta(days=730) <= t.on < before]
    if not inc:
        return 0.0
    months = max(1.0, (before - min(t.on for t in inc)).days / 30.4)
    return sum(t.amount for t in inc) / min(months, 24)


def _apply(txs: list[Tx], e: Event, rng) -> list[Tx]:
    cfg, ben = CONFIG["events"], CONFIG["benefit"]
    month = _monthly_income(txs, e.on) or 300_000.0
    if e.kind == "job_loss":
        months = int(e.params.get("benefit_months", rng.integers(ben["months_min"], ben["months_max"] + 1)))
        back = e.params.get("reemploy_days")  # None: the job does not come back within the life
        stop = e.on + timedelta(days=back) if back is not None else date.max
        txs = [t for t in txs if not (t.category == "income" and t.on >= e.on and t.on < stop and t.merchant.startswith(EARNED))]
        amount = round(min(ben["rate"] * month, ben["max_month"]), -2)
        for k in range(months):
            txs.append(Tx(e.on + timedelta(days=ben["starts_after_days"] + 30 * k), amount, "income", merchant="Пособие по потере работы"))
    elif e.kind == "big_purchase":
        total, n = month * e.params["months"], int(e.params.get("installments", 0))
        if n:  # an instalment plan: equal monthly payments
            for k in range(n):
                txs.append(Tx(e.on + timedelta(days=30 * (k + 1)), -round(total / n, -2), "credit", merchant=f"Kaspi Рассрочка — событие {e.on:%Y-%m}"))
        else:
            txs.append(Tx(e.on, -round(total, -2), "shopping", merchant=f"Крупная покупка: событие {e.on:%Y-%m}"))
    elif e.kind == "illness":
        total = month * e.params["months"]
        for k in range(5):
            txs.append(Tx(e.on + timedelta(days=int(k * cfg["illness_days"] / 5)), -round(total / 5, -2), "health", merchant="Клиника, лечение"))
        if e.params.get("lose_income", False):
            end = e.on + timedelta(days=cfg["illness_income_loss_days"])
            txs = [t for t in txs if not (t.category == "income" and e.on <= t.on < end and t.merchant.startswith(EARNED))]
    elif e.kind == "delinquency":
        pay = sorted((t for t in txs if t.category == "credit" and t.amount < 0 and t.on >= e.on), key=lambda t: t.on)
        if len(pay) >= 2:
            txs = [t for t in txs if t is not pay[0]]
            penalty = -round(-pay[0].amount * cfg["delinquency_penalty_daily"] * 30, -1)
            txs.append(Tx(pay[1].on, penalty, "credit", merchant="Пеня за просрочку"))
    return txs


def generate_kz(profile: str, region: str, start: date, end: date, seed: int, events: list[Event] | str = "auto",
                shock: float | None = None) -> KZLife:
    """One life. `events`: "auto" draws them by chance, [] gives none, a list sets them. `shock`: the share by which the
    level of spending jumps on a random day (inflation shock), None for none."""
    if profile not in PROFILES or region not in REGIONS:
        raise KeyError(f"profile {profile!r} or region {region!r} is unknown")
    rng = np.random.default_rng([seed, 1177])
    p, income = _profile(rng, profile, region, shock, start)
    shock_at, p = p.shock, replace(p, shock=None)  # the level is fitted without the shock: the shock is a surprise on top
    life = sl.generate(p, start, end, seed)
    # the everyday level is scaled so that the whole life spends `ratio` of its income (the amounts of the everyday spending
    # and of the one-offs grow with the level, the draws do not: one pass is exact)
    income_all = sum(t.amount for t in life.txs if t.category == "income")
    other = {"housing", "credit", "subscriptions", "education"}
    variable = -sum(t.amount for t in life.txs if t.amount < 0 and t.category not in other)
    fixed = -sum(t.amount for t in life.txs if t.amount < 0 and t.category in other)
    if variable > 0 and income_all > 0:
        k = min(max((p.ratio * income_all - fixed) / variable, 0.2), 2.0)
        p = replace(p, level=p.level * k)
    p = replace(p, shock=shock_at)
    if variable > 0 and income_all > 0 or shock_at:
        life = sl.generate(p, start, end, seed)
    txs = list(life.txs)

    delays: list[tuple[date, int]] = []
    c = CONFIG["salary"]
    for i, t in enumerate(txs):
        if t.category == "income" and t.merchant.startswith("ТОО") and rng.random() < c["delay_prob"]:
            days = int(rng.choice(c["delay_days"]))
            if t.on + timedelta(days=days) <= end:
                txs[i] = replace(t, on=t.on + timedelta(days=days))
                delays.append((t.on, days))

    evs = random_events(profile, start, end, rng) if events == "auto" else list(events)
    for e in evs:
        if e.kind == "illness" and p.income == "irregular":
            e.params.setdefault("lose_income", True)
        txs = _apply(txs, e, rng)
    txs = sorted((t for t in txs if t.on <= end), key=lambda t: t.on)

    o = CONFIG["opening_balance"]
    opening = round(float(p.level * o["median_days_of_spend"] * math.exp(rng.normal(0, o["sigma"]))), -2)
    return KZLife(sl.Life(txs, life.truth), profile, region, income, opening, evs, delays)


def balances(kz: KZLife) -> np.ndarray:
    """The balance of the current account at the end of each day: at a month end what is above the start buffer plus a month of spending goes to savings, which cover a shortfall first."""
    start, end = kz.life.truth.start, kz.life.truth.end
    net = np.zeros((end - start).days + 1)
    for t in kz.txs:
        net[(t.on - start).days] += t.amount
    out = np.empty_like(net)
    months = max(1.0, len(net) / 30.4)
    cap = kz.opening + sum(-t.amount for t in kz.txs if t.amount < 0) / months  # the opening buffer and a month of spending
    bal = kz.opening
    savings = 0.0
    for i, v in enumerate(net):
        bal += v
        if bal < 0 and savings > 0:  # a shortfall is covered by savings first: a gap is when the money is really out
            take = min(savings, -bal)
            bal, savings = bal + take, savings - take
        day = start + timedelta(days=i)
        if (day + timedelta(days=1)).month != day.month and bal > cap:
            savings, bal = savings + bal - cap, cap  # the month end: what is above the cap goes to savings
        out[i] = bal
    return out


def gap_labels(kz: KZLife, step: int = 14, min_history: int = 90, horizons: tuple[int, ...] | None = None) -> list[dict]:
    """For every origin date: the balance before it and, per horizon h, whether the balance is below zero on any day
    of the h days from the origin (1/0; None when the life ends before the horizon)."""
    horizons = horizons or tuple(CONFIG["horizons_days"])
    bal = balances(kz)
    start = kz.life.truth.start
    out = []
    for i in range(min_history, len(bal), step):
        row = {"origin": start + timedelta(days=i), "balance": float(bal[i - 1])}
        for h in horizons:
            row[f"gap{h}"] = int(bal[i:i + h].min() < 0) if i + h <= len(bal) else None
            row[f"min{h}"] = float(bal[i:i + h].min()) if i + h <= len(bal) else None
        out.append(row)
    return out


def base_rates(labels: list[dict]) -> dict[str, float]:
    out = {}
    for h in CONFIG["horizons_days"]:
        v = [r[f"gap{h}"] for r in labels if r[f"gap{h}"] is not None]
        out[f"gap{h}"] = sum(v) / len(v) if v else float("nan")
    return out


def structure(kz: KZLife) -> dict[str, float]:
    """Shares of spending by the groups of the household survey (S1): to compare with `expense_structure` of the config.
    food = food + cafe; nonfood = shopping; paid services = housing, transport, health, education, leisure; loan = credit."""
    groups = {"food": ("food", "cafe"), "nonfood": ("shopping",), "paid_services": ("housing", "transport", "health", "education", "leisure"),
              "loan": ("credit",)}
    spent = {k: 0.0 for k in groups}
    for t in kz.txs:
        if t.amount < 0:
            for g, cats in groups.items():
                if t.category in cats:
                    spent[g] -= t.amount
    total = sum(spent.values()) or 1.0
    return {g: round(100 * v / total, 1) for g, v in spent.items()}


def report(lives: int = 60, years: float = 3.0, start: date = date(2024, 1, 1)) -> str:
    """A table of the base rates of a gap and of the structure of spending per profile and region (for the README)."""
    end = start + timedelta(days=int(years * 365) - 1)
    lines = ["| профиль | регион | доход, медиана ₸ | разрыв 30 д. | 60 д. | 90 д. | еда | непрод. | услуги | кредиты |", "|---|---|---|---|---|---|---|---|---|---|"]
    for prof in PROFILES:
        for reg in ("rk", "almaty", "astana", "south", "mangistau"):
            rates, st, inc = [], [], []
            for seed in range(lives):
                k = generate_kz(prof, reg, start, end, seed)
                rates.append(base_rates(gap_labels(k)))
                st.append(structure(k))
                inc.append(k.income_month)
            m = lambda xs, key: sum(x[key] for x in xs) / len(xs)  # noqa: E731
            lines.append(f"| {prof} | {reg} | {int(np.median(inc)):,} | {m(rates, 'gap30'):.0%} | {m(rates, 'gap60'):.0%} | {m(rates, 'gap90'):.0%} | "
                         f"{m(st, 'food'):.0f}% | {m(st, 'nonfood'):.0f}% | {m(st, 'paid_services'):.0f}% | {m(st, 'loan'):.0f}% |".replace(",", " "))
    return "\n".join(lines)


if __name__ == "__main__":
    print(report())
