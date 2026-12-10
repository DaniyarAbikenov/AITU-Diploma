"""One-off large purchases (an exam fee, a repair, a laptop, a trip) apart from the everyday background.

Such a purchase should not raise the "usual" level of spending, and it should not vanish from the risk either. A
purchase is taken as one-off when it is large for its category (above median + k x MAD of the category's purchases)
and large for the month (above a share of the usual monthly spending), and its merchant is rare in the history.
No machine learning: the thresholds are chosen by the backtest. A purchase the user linked to a planned item is not
everyday spending at all (Tx.obligation), so the user's own marks always win over this guess.

The forecast then draws the background from the days without one-offs and adds one-offs as rare jumps: on average
`rate` a year, sizes drawn from the user's own past one-offs."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import date

import numpy as np

from app.engine.spend_models import Fit, LevelShapeFit, Series, Spec

MIN_CATEGORY_SAMPLES = 8  # fewer purchases in a category: its scale is read from all purchases


@dataclass(frozen=True)
class Rule:
    k: float = 5.0  # MAD multiples above the category median
    share: float = 0.15  # of the usual monthly spending
    max_repeat: int = 2  # a merchant seen more often than this is not one-off


def detect(s: Series, rule: Rule = Rule()) -> list:
    """The one-off purchases among the history's everyday operations."""
    ev = s.events
    if len(ev) < MIN_CATEGORY_SAMPLES or not s.n:
        return []
    amounts = np.array([-e.amount for e in ev])
    by_cat: dict[str, list[float]] = {}
    for e in ev:
        by_cat.setdefault(e.category, []).append(-e.amount)

    def bar(values) -> float:
        v = np.asarray(values)
        med = np.median(v)
        return float(med + rule.k * 1.4826 * np.median(np.abs(v - med)))

    overall = bar(amounts)
    cat_bar = {c: bar(v) if len(v) >= MIN_CATEGORY_SAMPLES else overall for c, v in by_cat.items()}
    month = float(s.tail(90).mean()) * 30
    seen = Counter(e.merchant for e in ev)
    return [e for e in ev if -e.amount > max(cat_bar[e.category], rule.share * month)
            and (not e.merchant or seen[e.merchant] <= rule.max_repeat)]


def without(s: Series, oneoffs: list) -> Series:
    """The same history with the one-off purchases taken out of the daily sums."""
    values = s.values.copy()
    cats = {c: v.copy() for c, v in s.cats.items()}
    for e in oneoffs:
        i = (e.on - s.start).days
        values[i] += e.amount  # amount is negative
        cats[e.category][i] += e.amount
    drop = {id(e) for e in oneoffs}
    return Series(s.as_of, s.start, np.maximum(values, 0), cats, [e for e in s.events if id(e) not in drop], s.incomes)


class OneOffFit(Fit):
    def __init__(self, s: Series, spec: Spec, rule: Rule, jumps: bool = True):
        self.found = detect(s, rule)
        self.background = LevelShapeFit(without(s, self.found), spec)
        years = max(s.n, 180) / 365  # at least half a year: one purchase in a short history is not two a year
        self.rate = len(self.found) / years if jumps else 0.0
        self.sizes = np.array([-e.amount for e in self.found])

    def mean(self, days: list[date]) -> np.ndarray:
        jump = self.rate / 365 * float(self.sizes.mean()) if self.rate else 0.0
        return self.background.mean(days) + jump

    def draw(self, days, n, rng):
        out = self.background.draw(days, n, rng)
        if self.rate:
            hit = rng.random((n, len(days))) < self.rate / 365
            k = int(hit.sum())
            if k:
                out[hit] += self.sizes[rng.integers(len(self.sizes), size=k)]
        return out


def _register() -> None:
    from app.engine.spend_models import Method, register

    flat = Spec("mean", 90, weekday=False, calendar=("none",))
    week = Spec("mean", 90)
    for name, spec, rule, jumps, note in (
            ("oneoff_k5", flat, Rule(5, 0.15, 2), True, "фон без разовых покупок + разовые как редкие скачки (k = 5, 15% месяца)"),
            ("oneoff_k3", flat, Rule(3, 0.10, 2), True, "то же, порог ниже (k = 3, 10% месяца)"),
            ("oneoff_k8", flat, Rule(8, 0.25, 2), True, "то же, порог выше (k = 8, 25% месяца)"),
            ("oneoff_anymerchant", flat, Rule(5, 0.15, 10 ** 6), True, "то же, без условия редкого продавца"),
            ("oneoff_week", week, Rule(5, 0.15, 2), True, "фон с формой недели + разовые скачки"),
            ("oneoff_dropped", flat, Rule(5, 0.15, 2), False, "фон без разовых, сами разовые выброшены (для сравнения)"),
            ("oneoff_unc", Spec("mean", 90, weekday=False, calendar=("none",), level_sd=True), Rule(5, 0.15, 2), True,
             "разовые отдельно + неопределённость уровня"),
            ("oneoff_unc_block", Spec("mean", 90, weekday=False, calendar=("none",), level_sd=True, block=7),
             Rule(5, 0.15, 2), True, "разовые отдельно + неопределённость уровня + блочный бутстрэп")):
        register(Method(name, lambda s, spec=spec, rule=rule, jumps=jumps: OneOffFit(s, spec, rule, jumps), note))


_register()
