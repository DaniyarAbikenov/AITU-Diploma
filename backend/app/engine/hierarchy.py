"""A general model with a personal correction for short histories (task 9 of the forecast plan).

With a few weeks of operations the person's own average is noisy. The general model says how much people spend on
everyday things per tenge of income (`PRIOR_RATIO`, found on synthetic training lives by
evaluation/history_length.py); the person's own level corrects it with the weight w = n / (n + k), n = days of
history. Without income in the visible history there is no general level, and the person's own one stays as it is."""
from __future__ import annotations

import numpy as np

PRIOR_RATIO: float | None = None  # everyday spending per tenge of income; None = not fitted, the methods change nothing
WINDOW = 90


def income_per_day(s) -> float | None:
    """Income per day over the visible history (at most 90 days); none seen = unknown."""
    days = min(s.n, WINDOW)
    if days <= 0:
        return None
    since = s.as_of.toordinal() - days
    got = sum(a for d, a in s.incomes if d.toordinal() >= since)
    return got / max(days, 30) if got > 0 else None  # a single salary in two weeks is a month's income, not two


def prior_level(s, ratio: float | None) -> float | None:
    inc = income_per_day(s)
    return ratio * inc if ratio and inc else None


class HierFit:
    def __init__(self, base, s, k: float, ratio: float | None):
        self.base = base
        n = min(s.n, WINDOW)
        prior = prior_level(s, ratio)
        own = float(np.mean(s.tail(WINDOW))) if s.n else 0.0
        if prior is None:
            self.mult, self.add = 1.0, 0.0
        else:
            w = n / (n + k)
            level = w * own + (1 - w) * prior
            self.mult, self.add = (level / own, 0.0) if own > 0 else (0.0, level)

    def mean(self, days):
        return self.base.mean(days) * self.mult + self.add

    def draw(self, days, n, rng):
        return self.base.draw(days, n, rng) * self.mult + self.add


def _register() -> None:
    from app.engine.spend_models import METHODS, Method, register

    base = METHODS["oneoff_unc"]
    for k in (7, 15, 30, 60, 120):
        register(Method(f"hier_k{k}", lambda s, k=k: HierFit(base.fit(s), s, k, PRIOR_RATIO),
                        f"общий уровень (доля дохода) + личная поправка, w = n/(n+{k})"))


_register()
