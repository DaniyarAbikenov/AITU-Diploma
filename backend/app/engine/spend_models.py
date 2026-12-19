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
from app.engine import calendar_features as cal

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
    macro: object | None = None  # published inflation and dollar rate (engine/external.py), None = not used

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
                      [e for e in self.events if e.on < t], [i for i in self.incomes if i[0] <= t],
                      self.macro.until(t) if self.macro is not None else None)

    def only(self, category: str | set[str]) -> Series:
        keep = {category} if isinstance(category, str) else category
        values = sum((v for c, v in self.cats.items() if c in keep), np.zeros(self.n))
        return Series(self.as_of, self.start, values, {c: v for c, v in self.cats.items() if c in keep},
                      [e for e in self.events if e.category in keep], self.incomes, self.macro)


def series(txs, as_of: date, max_days: int = MAX_DAYS, macro=None) -> Series:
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
        if t.earned and t.on <= as_of:
            incomes.append((t.on, t.amount))
        if start <= t.on < as_of and is_everyday(t):
            i = (t.on - start).days
            values[i] += -t.amount
            cats.setdefault(t.category, np.zeros(n))[i] += -t.amount
            events.append(t)
    incomes.sort()
    return Series(as_of, start, values, cats, events, incomes, macro.until(as_of) if macro is not None else None)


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
    k: float = 4.0  # shrinkage of the weekday factors, in observations
    calendar: tuple[str, ...] = ()  # more day factors: payday, monthpart, holiday, season (engine/calendar_features.py)
    season_k: float = 1.0  # shrinkage of a month-of-year factor, in years seen
    long_calendar: bool = False  # payday and month-part factors from the whole history, not only from the window
    level_sd: bool = False  # the level itself is uncertain: a random walk of 30-day blocks per path
    block: int = 0  # draw the residuals in blocks of this many consecutive days (0: day by day)


LEVEL_BLOCK = 28  # days of a block whose sums tell how much the level moves
DEFAULT_LEVEL_SD = 0.12  # when the history has fewer than four blocks (found on synthetic lives, see task 7)


def level_sd(values: np.ndarray) -> float:
    """How much the everyday level moves from one 4-week block to the next, as a log-scale standard deviation, with
    the part that is only the noise of single days taken out. Too short a history gives the general value."""
    k = len(values) // LEVEL_BLOCK
    if k < 4:
        return DEFAULT_LEVEL_SD
    blocks = values[len(values) - k * LEVEL_BLOCK:].reshape(k, LEVEL_BLOCK).sum(axis=1)
    if (blocks <= 0).any() or values.mean() <= 0:
        return DEFAULT_LEVEL_SD
    observed = float(np.var(np.log(blocks), ddof=1))
    noise = float(values.var() / (LEVEL_BLOCK * values.mean() ** 2))
    return float(np.sqrt(max(0.0, observed - noise)))


SHRINK = {"payday": 10.0, "monthpart": 10.0, "holiday": 3.0}
LONG = ("season", "holiday")  # rare days: read from the whole history, not only from the window


class LevelShapeFit(Fit):
    """Spending of a day = level x calendar factor of the day x a residual drawn from the history.

    The residuals are the window's days divided by their own calendar factor, so a draw keeps the real mix of quiet
    days and big shopping days; the level sets the scale (mean of the residual pool = 1). Each calendar factor is the
    mean of its days over the mean of all days, pulled towards 1 when it is seen rarely (`shrink`)."""

    def __init__(self, s: Series, spec: Spec):
        self.spec = spec
        self.as_of = s.as_of
        self.wd = np.ones(7)
        self.factors: dict[str, dict] = {}
        self.pay_hist: list[date] = []
        self.pay_next: list[date] = []
        if "payday" in spec.calendar:
            usual = cal.paydays(s.incomes, s.as_of)
            if usual:
                big = max(a for _, a in s.incomes) / 5
                self.pay_hist = [d for d, a in s.incomes if a >= big]
                self.pay_next = cal.projected_paydays(usual, s.as_of - timedelta(days=40), s.as_of + timedelta(days=400))
        all_days, all_values = s.dates(), s.values
        if "season" in spec.calendar:
            self.factors["season"] = _season(all_days, all_values, spec.season_k)
        if "holiday" in spec.calendar and len(all_values):
            adj = all_values / np.array([self.factor(d) for d in all_days])
            self.factors["holiday"] = _factors(all_days, adj, cal.holiday_kind, SHRINK["holiday"])
        values = s.tail(spec.window)
        days = s.dates(spec.window)
        for fam in ("payday", "monthpart"):
            fv, fd = (all_values, all_days) if spec.long_calendar else (values, days)
            if fam in spec.calendar and len(fv) and (fam != "payday" or self.pay_hist):
                adj = fv / np.array([self.factor(d) for d in fd])
                self.factors[fam] = _factors(fd, adj, lambda d, f=fam: self.key(f, d), SHRINK[fam])
        if spec.weekday and len(values) and values.mean() > 0:
            adj = values / np.array([self.factor(d) for d in days])
            m = adj.mean()
            for w in range(7):
                obs = adj[[d.weekday() == w for d in days]]
                if len(obs) and m > 0:
                    self.wd[w] = shrink(obs.mean() / m, len(obs), spec.k)
            self.wd /= self.wd.mean()
        f = np.array([self.factor(d) for d in days])
        resid = values / f if len(values) else values
        mean = resid.mean() if len(resid) else 0.0
        self.pool = resid / mean if mean > 0 else np.zeros(len(resid))
        base = values if not spec.calendar else resid  # task-2 methods keep their level of the raw days
        self.level = level_of(base, spec.level) if mean > 0 else 0.0
        self.sigma = level_sd(s.tail(365)) if spec.level_sd else 0.0

    def key(self, family: str, d: date):
        if family == "payday":
            pays = self.pay_hist if d < self.as_of else self.pay_next  # past days: real incomes; ahead: the usual days
            after = cal.days_after_income(d, pays)
            return "after" if after is not None and after <= 2 else "other"
        if family == "monthpart":
            return cal.month_part(d)
        if family == "holiday":
            return cal.holiday_kind(d)
        if family == "season":
            return d.month
        raise ValueError(family)

    def factor(self, d: date) -> float:
        f = float(self.wd[d.weekday()])
        for fam, table in self.factors.items():
            f *= table.get(self.key(fam, d), 1.0)
        return f

    def mean(self, days):
        return np.array([self.level * self.factor(d) for d in days])

    def draw(self, days, n, rng):
        if not len(self.pool):
            return np.zeros((n, len(days)))
        u = rng.random((n, len(days)))
        f = self.mean(days)
        b = self.spec.block
        if b and len(self.pool) >= b:
            # whole weeks of the history in a row: a busy week stays busy, days are not independent
            starts = (rng.random((n, -(-len(days) // b))) * (len(self.pool) - b + 1)).astype(int)
            idx = (starts[:, :, None] + np.arange(b)[None, None, :]).reshape(n, -1)[:, :len(days)]
            out = self.pool[idx] * f
        else:
            out = _pick(self.pool, u) * f
        if self.sigma:
            # the level of each 30-day block walks away from today's estimate; the mean stays the same
            k = -(-len(days) // 30)
            walk = np.cumsum(rng.normal(0, self.sigma, (n, k)), axis=1)
            walk -= self.sigma ** 2 * np.arange(1, k + 1) / 2
            out *= np.exp(np.repeat(walk, 30, axis=1)[:, :len(days)])
        return out


def _factors(days: list[date], values: np.ndarray, key, k: float) -> dict:
    """Mean of each key's days over the mean of all days, shrunk to 1 by k observations."""
    m = values.mean() if len(values) else 0.0
    if m <= 0:
        return {}
    groups: dict = {}
    for d, v in zip(days, values, strict=True):
        groups.setdefault(key(d), []).append(v)
    return {g: shrink(float(np.mean(v)) / m, len(v), k) for g, v in groups.items()}


def _season(days: list[date], values: np.ndarray, k: float = 1.0) -> dict:
    """Month of the year: each complete month against the 12 months around it (so the trend of prices and habits does
    not count as season), averaged over the years and pulled to 1. Needs 13 months, else no factor."""
    months: dict[tuple[int, int], list[float]] = {}
    for d, v in zip(days, values, strict=True):
        months.setdefault((d.year, d.month), []).append(v)
    complete = [ym for ym, v in months.items() if len(v) >= 28]
    complete.sort()
    if len(complete) < 13:
        return {}
    mean = {ym: float(np.mean(months[ym])) for ym in complete}
    ratios: dict[int, list[float]] = {}
    for i, ym in enumerate(complete):
        around = [mean[x] for x in complete[max(0, i - 6):i + 6] if x != ym]
        if len(around) >= 10 and np.mean(around) > 0:
            ratios.setdefault(ym[1], []).append(mean[ym] / float(np.mean(around)))
    return {m: shrink(float(np.mean(r)), len(r), k) for m, r in ratios.items()}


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

for _name, _cal, _note in (
        ("cal_flat", (), "уровень за 90 дней без календаря"),
        ("cal_week", (), "уровень × день недели"),
        ("cal_week_pay", ("payday",), "+ три дня после дохода"),
        ("cal_week_month", ("monthpart",), "+ начало/конец месяца"),
        ("cal_week_holiday", ("holiday",), "+ праздники РК и канун"),
        ("cal_week_season", ("season",), "+ месяц года (если история ≥ 13 мес.)"),
        ("cal_all", ("payday", "monthpart", "holiday", "season"), "+ все календарные признаки")):
    level_method(_name, Spec("mean", 90, weekday=_name != "cal_flat", calendar=_cal or ("none",)), _note)

level_method("cal_week_pay_long", Spec("mean", 90, calendar=("payday",), long_calendar=True), "+ дни после дохода, оценка по всей истории")
level_method("cal_week_season_k3", Spec("mean", 90, calendar=("season",), season_k=3.0), "+ месяц года, сильнее сжатие к 1 (k = 3 года)")

# ---------------------------------------------------------------- per category: the method chosen inside the history
MIN_ACTIVE_DAYS = 15  # a category with fewer days of spending in the window goes to "the rest"
CANDIDATES: dict[str, Spec] = {
    "flat_90d": Spec("mean", 90, weekday=False, calendar=("none",)),
    "week_90d": Spec("mean", 90),
    "mean_180d": Spec("mean", 180),
    "median_week_90d": Spec("median_week", 90),
    "ewm4w_180d": Spec("ewm4", 180),
}


def choose(s: Series, candidates: dict[str, Spec], inner: int = 3, horizon: int = 30, min_train: int = 60) -> str:
    """The candidate with the least absolute error of the `horizon`-day sum on `inner` earlier origins of the same
    history (t - 30, t - 60, ...): chosen on the past only, then used after t. The first candidate when the history is
    too short to check."""
    errors = dict.fromkeys(candidates, 0.0)
    checked = 0
    for j in range(1, inner + 1):
        t = s.as_of - timedelta(days=horizon * j)
        if (t - s.start).days < min_train:
            break
        past = s.until(t)
        i = (t - s.start).days
        actual = float(s.values[i:i + horizon].sum())
        days = forecast_days(t, horizon)
        for name, spec in candidates.items():
            errors[name] += abs(float(LevelShapeFit(past, spec).mean(days).sum()) - actual)
        checked += 1
    if not checked:
        return next(iter(candidates))
    return min(errors, key=lambda k: errors[k])


class ByCategoryFit(Fit):
    """Everyday spending as the sum of its categories, each with its own method; rare categories together."""

    def __init__(self, s: Series, candidates: dict[str, Spec], select: bool = True, window: int = 90,
                 min_active: int = MIN_ACTIVE_DAYS):
        active = {c for c, v in s.cats.items() if np.count_nonzero(v[-window:]) >= min_active}
        groups: dict[str, set[str]] = {c: {c} for c in sorted(active)}
        rest = set(s.cats) - active
        if rest:
            groups["rest"] = rest
        self.choice: dict[str, str] = {}
        self.fits: list[Fit] = []
        for name, cats in groups.items():
            part = s.only(cats)
            how = choose(part, candidates) if select else next(iter(candidates))
            self.choice[name] = how
            self.fits.append(LevelShapeFit(part, candidates[how]))

    def mean(self, days):
        return sum((f.mean(days) for f in self.fits), np.zeros(len(days)))

    def draw(self, days, n, rng):
        out = np.zeros((n, len(days)))
        for f, child in zip(self.fits, rng.spawn(len(self.fits)), strict=True):
            out += f.draw(days, n, child)
        return out


register(Method("cat_split_flat", lambda s: ByCategoryFit(s, {"flat_90d": CANDIDATES["flat_90d"]}, select=False),
                "сумма категорий, у каждой уровень за 90 дней"))
register(Method("cat_best", lambda s: ByCategoryFit(s, CANDIDATES), "у каждой категории свой метод, выбранный по её прошлому"))
register(Method("cat_best_min30", lambda s: ByCategoryFit(s, CANDIDATES, min_active=30),
                "то же, отдельно только категории с ≥ 30 днями трат из 90"))
register(Method("one_best", lambda s: LevelShapeFit(s, CANDIDATES[choose(s, CANDIDATES)]),
                "один метод на все траты, выбранный по прошлому пользователя"))

_flat = dict(weekday=False, calendar=("none",))
level_method("unc_level", Spec("mean", 90, level_sd=True, **_flat), "уровень 90 дней + неопределённость самого уровня (случайное блуждание по месяцам)")
level_method("unc_block", Spec("mean", 90, block=7, **_flat), "уровень 90 дней, остатки неделями подряд (блочный бутстрэп)")
level_method("unc_level_block", Spec("mean", 90, level_sd=True, block=7, **_flat), "неопределённость уровня + блочный бутстрэп")

# the order matters: the other two build on the one-off methods
# isort: off
from app.engine import outliers as _outliers  # noqa: E402,F401 - registers the one-off methods
from app.engine import external as _external  # noqa: E402,F401 - registers the methods with inflation and the dollar
from app.engine import hierarchy as _hierarchy  # noqa: E402,F401 - registers the general level + personal correction
# isort: on
# The method of the app; changed only after a backtest win on synthetic lives and on a real history
# (evaluation/results/README.md, task 7): one-off purchases apart, the level itself uncertain, calibrated bands.
DEFAULT = "oneoff_unc"


def forecast_days(as_of: date, days: int) -> list[date]:
    return [as_of + timedelta(days=i + 1) for i in range(days)]


def draw(name: str, s: Series, days: int, n: int, seed: int) -> np.ndarray:
    """(n, days) draws of everyday spending; column i is as_of + i + 1."""
    return METHODS[name].fit(s).draw(forecast_days(s.as_of, days), n, np.random.default_rng(seed))
