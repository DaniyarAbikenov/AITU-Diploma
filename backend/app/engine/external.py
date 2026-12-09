"""External features of everyday spending: official inflation and the dollar rate (task 8 of the forecast plan).

The level of spending is an average of the last 90 days, so it lags the prices: on the day of the forecast it is
the price level of about 45 days ago. Two corrections, each only from what was published by the forecast day:

  * inflation: the level of each category grows by the latest published y/y inflation of its group (catalog.py
    names the group: food, non-food, services; without its own series a category takes the headline one) from the
    middle of the window to each future day;
  * the dollar: when the rate on the forecast day differs from its average over the window, imported goods follow
    with the category's pass-through share (catalog.py, the same share the stress module uses).

Publication: the bureau publishes the inflation of month M in the first days of M+1 (`PUBLISHED_DAY`); the National
Bank's rate of a day is known on that day. Nothing later is ever read (`Macro.until`)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

import numpy as np

from app.catalog import CATEGORIES

PUBLISHED_DAY = 5  # the inflation of month M is taken as known from the 5th of M+1
CPI_GROUP = {c[0]: c[3] for c in CATEGORIES}
FX_SHARE = {c[0]: c[4] for c in CATEGORIES}


def published(month: date) -> date:
    nxt = date(month.year + (month.month == 12), month.month % 12 + 1, 1)
    return nxt + timedelta(days=PUBLISHED_DAY - 1)


@dataclass
class Macro:
    cpi: dict[date, dict[str, float]] = field(default_factory=dict)  # month of the data -> {code: % to a year ago}
    usd: dict[date, float] = field(default_factory=dict)  # day -> tenge per dollar

    def __post_init__(self):
        self._cpi_months = sorted(self.cpi)
        self._usd_days = sorted(self.usd)

    def until(self, t: date) -> Macro:
        """What had been published by day t."""
        return Macro({m: v for m, v in self.cpi.items() if published(m) <= t}, {d: v for d, v in self.usd.items() if d <= t})

    def inflation(self, t: date) -> dict[str, float] | None:
        """The latest y/y inflation by group published by day t."""
        known = [m for m in self._cpi_months if published(m) <= t]
        return self.cpi[known[-1]] if known else None

    def rate(self, t: date) -> float | None:
        i = int(np.searchsorted(self._usd_days, t, side="right"))
        return self.usd[self._usd_days[i - 1]] if i else None


def shares(s, window: int = 90) -> dict[str, float]:
    total = float(s.tail(window).sum())
    if total <= 0:
        return {}
    return {c: float(v[-window:].sum()) / total for c, v in s.cats.items() if v[-window:].sum() > 0}


def factors(s, days: list[date], macro: Macro, cpi: bool = True, fx: bool = True, window: int = 90) -> np.ndarray:
    """Multiplier of the window's level for each future day, from what was published by s.as_of."""
    out = np.ones(len(days))
    w = shares(s, window)
    if not w:
        return out
    mid = s.as_of - timedelta(days=min(window, s.n) / 2)
    pi = macro.inflation(s.as_of) if cpi else None
    now = macro.rate(s.as_of) if fx else None
    ratio = 1.0
    if now:
        past = [r for r in (macro.rate(s.as_of - timedelta(days=k)) for k in range(0, min(window, s.n), 7)) if r]
        ratio = now / float(np.mean(past)) if past else 1.0
    years = np.array([(d - mid).days / 365 for d in days])
    total = np.zeros(len(days))
    for c, share in w.items():
        f = np.ones(len(days))
        if pi:
            rate = pi.get(CPI_GROUP.get(c) or "cpi", pi.get("cpi"))
            if rate is not None:
                f = (1 + rate / 100) ** years
        if ratio != 1.0:
            f = f * (1 + FX_SHARE.get(c, 0.0) * (ratio - 1))
        total += share * f
    return total


class MacroFit:
    """A method's fit with its level moved by inflation and the dollar since the middle of its window."""

    def __init__(self, base, s, macro: Macro | None, cpi: bool, fx: bool):
        self.base, self.s, self.macro, self.cpi, self.fx = base, s, macro, cpi, fx

    def _f(self, days):
        return factors(self.s, days, self.macro, self.cpi, self.fx) if self.macro else np.ones(len(days))

    def mean(self, days):
        return self.base.mean(days) * self._f(days)

    def draw(self, days, n, rng):
        return self.base.draw(days, n, rng) * self._f(days)[None, :]


def _register() -> None:
    from app.engine.spend_models import METHODS, Method, register

    for name, cpi, fx, note in (("ext_cpi", True, False, "инфляция по группам (stat.gov.kz) от середины окна"),
                                ("ext_fx", False, True, "курс доллара (НБ РК) для импортных категорий"),
                                ("ext_both", True, True, "инфляция + курс доллара")):
        base = METHODS["oneoff_unc"]
        register(Method(name, lambda s, base=base, cpi=cpi, fx=fx: MacroFit(base.fit(s), s, getattr(s, "macro", None), cpi, fx),
                        "разовые отдельно + неопределённость уровня + " + note))


_register()
