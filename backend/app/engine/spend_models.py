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

# ---------------------------------------------------------------- level x shape: the family of the new methods
def weekly_sums(values: np.ndarray) -> np.ndarray:
    """Sums of complete 7-day blocks counted back from the last day (oldest first)."""
    k = len(values) // 7
    return values[len(values) - 7 * k:].reshape(k, 7).sum(axis=1) if k else np.zeros(0)


def level_of(values: np.ndarray, how: str) -> float:
    """Everyday spending per day, the 'usual' level, by one of the estimators the backtest compares."""
    if not len(values):
        return 0.0
    if how == "mean":
        return float(values.mean())
    if how == "median_day":
        return float(np.median(values))
    weeks = weekly_sums(values)
    if how == "median_week":
        return float(np.median(weeks)) / 7 if len(weeks) else float(values.mean())
    if how.startswith("trim"):  # drop the top p% of days
        p = int(how[4:]) / 100
        cut = np.quantile(values, 1 - p)
        kept = values[values <= cut]
        return float(kept.mean()) if len(kept) else float(values.mean())
    if how.startswith("ewm"):  # weekly sums weighted by age, half-life in weeks
        if not len(weeks):
            return float(values.mean())
        hl = float(how[3:])
        w = 0.5 ** (np.arange(len(weeks))[::-1] / hl)
        return float((weeks * w).sum() / w.sum()) / 7
    raise ValueError(how)


def shrink(x: float, n: float, k: float) -> float:
    """A factor seen n times pulled towards 1: (n*x + k*1) / (n + k)."""
    return (n * x + k) / (n + k)


@dataclass
class Spec:
    level: str = "mean"
    window: int = 90
    weekday: bool = True
    k: float = 4.0  # shrinkage of calendar factors, in observations


class LevelShapeFit(Fit):
    """Spending of a day = level x calendar factor of the day x a residual drawn from the history.

    The residuals are the window's days divided by their own calendar factor, so a draw keeps the real mix of quiet
    days and big shopping days; the level sets the scale (mean of the residual pool = 1)."""

    def __init__(self, s: Series, spec: Spec):
        self.spec = spec
        values = s.tail(spec.window)
        days = s.dates(spec.window)
        self.wd = np.ones(7)
        if spec.weekday and len(values) and values.mean() > 0:
            m = values.mean()
            for w in range(7):
                obs = values[[d.weekday() == w for d in days]]
                if len(obs):
                    self.wd[w] = shrink(obs.mean() / m, len(obs), spec.k)
            self.wd /= self.wd.mean()
        f = np.array([self.factor(d) for d in days])
        resid = values / f if len(values) else values
        mean = resid.mean() if len(resid) else 0.0
        self.pool = resid / mean if mean > 0 else np.zeros(len(resid))
        self.level = level_of(values, spec.level) if mean > 0 else 0.0

    def factor(self, d: date) -> float:
        return float(self.wd[d.weekday()])

    def mean(self, days):
        return np.array([self.level * self.factor(d) for d in days])

    def draw(self, days, n, rng):
        if not len(self.pool):
            return np.zeros((n, len(days)))
        u = rng.random((n, len(days)))
        f = self.mean(days)
        return _pick(self.pool, u) * f


def level_method(name: str, spec: Spec, note: str) -> Method:
    return register(Method(name, lambda s, spec=spec: LevelShapeFit(s, spec), note))


for _w in (30, 60, 90, 180):
    level_method(f"mean_{_w}d", Spec("mean", _w), f"среднее за {_w} дней × форма недели")
level_method("median_day_90d", Spec("median_day", 90), "медиана дня за 90 дней × форма недели")
level_method("median_week_90d", Spec("median_week", 90), "медиана недельных сумм за 90 дней × форма недели")
level_method("median_week_180d", Spec("median_week", 180), "медиана недельных сумм за 180 дней × форма недели")
level_method("median_week_90d_flat", Spec("median_week", 90, weekday=False), "медиана недельных сумм за 90 дней, без формы недели")
level_method("trim5_90d", Spec("trim5", 90), "среднее без 5% самых дорогих дней × форма недели")
level_method("trim10_90d", Spec("trim10", 90), "среднее без 10% самых дорогих дней × форма недели")
for _hl in (2, 4, 8):
    level_method(f"ewm{_hl}w_180d", Spec(f"ewm{_hl}", 180), f"недельные суммы с полураспадом {_hl} нед. × форма недели")

DEFAULT = BASELINE  # the method of the app; changed only after a backtest win (synthetic and real history)


def forecast_days(as_of: date, days: int) -> list[date]:
    return [as_of + timedelta(days=i + 1) for i in range(days)]


def draw(name: str, s: Series, days: int, n: int, seed: int) -> np.ndarray:
    """(n, days) draws of everyday spending; column i is as_of + i + 1."""
    return METHODS[name].fit(s).draw(forecast_days(s.as_of, days), n, np.random.default_rng(seed))
