"""Everyday-spending models of the forecast: one interface, many methods, compared by the backtest.

A method reads the user's everyday spending up to the forecast day (never after it: `series` cuts the operations at
`as_of`) and gives (n, days) draws of everyday spending for the days after `as_of`, plus their expected value.
The app's own method stays the default ("weekday_90d": bootstrap of the same weekday over the last 90 days) until the
backtest (evaluation/backtest.py) shows that another one is better on synthetic data and on a real history.

Everyday spending is what the engines call variable spending: expenses outside loans and housing (they are
obligations), outside own savings and outside payments linked to an obligation or a planned item."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta

import numpy as np

from app.catalog import FIXED_CATEGORIES

MAX_DAYS = 800  # the longest history any method reads (a year-ago month needs a little over 13 months)


def is_everyday(t) -> bool:
    return t.amount < 0 and t.category not in FIXED_CATEGORIES and t.category != "savings" and not t.obligation


@dataclass
class Series:
    """Everyday spending of each day from `start` to the day before `as_of` (the forecast day is not complete)."""
    as_of: date
    start: date
    values: np.ndarray
    cats: dict[str, np.ndarray] = field(default_factory=dict)
    events: list = field(default_factory=list)  # the everyday operations behind `values`
    incomes: list = field(default_factory=list)  # income operations up to as_of, (date, amount)

    @property
    def n(self) -> int:
        return len(self.values)

    def dates(self, window: int | None = None) -> list[date]:
        k = self.n if window is None else min(window, self.n)
        return [self.as_of - timedelta(days=k - i) for i in range(k)]

    def tail(self, window: int) -> np.ndarray:
        return self.values[-window:] if window < self.n else self.values

    def until(self, t: date) -> Series:
        """The same history as it was seen on day t (t <= as_of)."""
        k = max(0, (t - self.start).days)
        return Series(t, self.start, self.values[:k], {c: v[:k] for c, v in self.cats.items()},
                      [e for e in self.events if e.on < t], [i for i in self.incomes if i[0] <= t])

    def only(self, category: str | set[str]) -> Series:
        keep = {category} if isinstance(category, str) else category
        values = sum((v for c, v in self.cats.items() if c in keep), np.zeros(self.n))
        return Series(self.as_of, self.start, values, {c: v for c, v in self.cats.items() if c in keep},
                      [e for e in self.events if e.category in keep], self.incomes)


def series(txs, as_of: date, max_days: int = MAX_DAYS) -> Series:
    """Daily everyday spending up to as_of. The history starts at the first operation of any kind (as in
    ledger._fill_variable_spend), so days before the statements are not read as days without spending."""
    first = min((t.on for t in txs), default=as_of)
    start = max(first, as_of - timedelta(days=max_days))
    n = max(0, (as_of - start).days)
    values = np.zeros(n)
    cats: dict[str, np.ndarray] = {}
    events = []
    incomes = []
    for t in txs:
        if t.amount > 0 and t.category == "income" and t.on <= as_of:
            incomes.append((t.on, t.amount))
        if start <= t.on < as_of and is_everyday(t):
            i = (t.on - start).days
            values[i] += -t.amount
            cats.setdefault(t.category, np.zeros(n))[i] += -t.amount
            events.append(t)
    incomes.sort()
    return Series(as_of, start, values, cats, events, incomes)


class Fit:
    """A fitted method: expected spending and draws for given future days."""

    def mean(self, days: list[date]) -> np.ndarray:  # pragma: no cover - interface
        raise NotImplementedError

    def draw(self, days: list[date], n: int, rng: np.random.Generator) -> np.ndarray:  # pragma: no cover
        raise NotImplementedError


@dataclass
class Method:
    name: str
    fit: Callable[[Series], Fit]
    note: str  # what it does, one line (reports and "how it is computed")
    kind: str = "model"  # naive | baseline | model


def _pick(pool: np.ndarray, u: np.ndarray) -> np.ndarray:
    return pool[np.minimum((u * len(pool)).astype(int), len(pool) - 1)]


# ---------------------------------------------------------------- the app's own method and the naive references
MIN_WEEKDAY_SAMPLES = 6
BASELINE = "weekday_90d"


class WeekdayFit(Fit):
    """Bootstrap of the same weekday over the window, all days when a weekday has too few of them. With
    rng = default_rng(seed) the draws are exactly those of montecarlo.draw_spend."""

    def __init__(self, s: Series, window: int):
        values = s.tail(window)
        days = s.dates(window)
        self.all = values
        self.by_weekday = {w: np.array([v for d, v in zip(days, values, strict=True) if d.weekday() == w]) for w in range(7)}

    def pool(self, d: date) -> np.ndarray:
        p = self.by_weekday.get(d.weekday())
        return self.all if p is None or len(p) < MIN_WEEKDAY_SAMPLES else p

    def mean(self, days):
        return np.array([self.pool(d).mean() if len(self.pool(d)) else 0.0 for d in days])

    def draw(self, days, n, rng):
        u = rng.random((n, len(days)))
        out = np.zeros((n, len(days)))
        for i, d in enumerate(days):
            p = self.pool(d)
            if len(p):
                out[:, i] = _pick(p, u[:, i])
        return out


class ConstFit(Fit):
    def __init__(self, level: float):
        self.level = max(0.0, float(level))

    def mean(self, days):
        return np.full(len(days), self.level)

    def draw(self, days, n, rng):
        return np.full((n, len(days)), self.level)


class IidFit(Fit):
    """Bootstrap of all days of the window, weekdays ignored."""

    def __init__(self, values: np.ndarray):
        self.pool = values

    def mean(self, days):
        return np.full(len(days), self.pool.mean() if len(self.pool) else 0.0)

    def draw(self, days, n, rng):
        u = rng.random((n, len(days)))
        return _pick(self.pool, u) if len(self.pool) else np.zeros((n, len(days)))


def _mean(v: np.ndarray) -> float:
    return float(v.mean()) if len(v) else 0.0


METHODS: dict[str, Method] = {}


def register(m: Method) -> Method:
    METHODS[m.name] = m
    return m


register(Method(BASELINE, lambda s: WeekdayFit(s, 90), "бутстрэп того же дня недели за 90 дней (метод приложения)", "baseline"))
register(Method("naive_last_day", lambda s: ConstFit(s.values[-1] if s.n else 0.0), "каждый день как вчера", "naive"))
register(Method("naive_mean_7d", lambda s: ConstFit(_mean(s.tail(7))), "каждый день как среднее за 7 дней", "naive"))
register(Method("naive_mean_90d", lambda s: ConstFit(_mean(s.tail(90))), "каждый день как среднее за 90 дней", "naive"))
register(Method("iid_90d", lambda s: IidFit(s.tail(90)), "бутстрэп всех дней за 90 дней без дня недели", "naive"))

DEFAULT = BASELINE  # the method of the app; changed only after a backtest win (synthetic and real history)


def forecast_days(as_of: date, days: int) -> list[date]:
    return [as_of + timedelta(days=i + 1) for i in range(days)]


def draw(name: str, s: Series, days: int, n: int, seed: int) -> np.ndarray:
    """(n, days) draws of everyday spending; column i is as_of + i + 1."""
    return METHODS[name].fit(s).draw(forecast_days(s.as_of, days), n, np.random.default_rng(seed))
