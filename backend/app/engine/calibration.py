"""Calibration of the forecast bands: make the 80% band hold the truth in about 8 cases out of 10.

The draws of everyday spending come from the user's own days, but the future is more uncertain than a resample of
the past: the level of spending moves, and the median of a skewed sum sits below what is really spent. The backtest
(evaluation/backtest.py) measures it; this module corrects it after the fact, by horizon:

  * shift: the median of the h-day sum is moved by the typical relative miss of the past origins;
  * scale: the spread around it is widened (or narrowed) by the factor that would have held the truth inside the 80%
    band in 80% of the past origins (a split-conformal quantile).

Personal factors come from the user's own past origins, nested: an origin only uses origins whose horizon had ended
before it. With few of them they lean on the general factors found on synthetic lives (`GENERAL`), w = n / (n + K).
Everything stays on the cumulative spending of each path, so a band of the balance moves with it."""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field

from pathlib import Path

import numpy as np

VERSION = "cal-1"
HORIZONS = (30, 60, 90)
LEVEL = 0.8
K = 12  # origins at which personal and general factors weigh the same


@dataclass
class Calibration:
    shift: dict[int, float] = field(default_factory=lambda: dict.fromkeys(HORIZONS, 0.0))
    scale: dict[int, float] = field(default_factory=lambda: dict.fromkeys(HORIZONS, 1.0))
    origins: int = 0
    source: str = "none"  # none | general | personal | personal+general
    version: str = VERSION
    quality: dict | None = None  # held-out backtest of the calibrated method (ADR-0008): wape30, intervalCoverage, ...

    def curve(self, days: int) -> tuple[np.ndarray, np.ndarray]:
        """Shift and scale for the cumulative spending of each day 1..days (flat before 30 and after 90)."""
        x = np.arange(1, days + 1)
        hs = list(HORIZONS)
        return (np.interp(x, hs, [self.shift[h] for h in hs]), np.interp(x, hs, [self.scale[h] for h in hs]))


def apply(draws: np.ndarray, cal: Calibration | None, fixed: np.ndarray | None = None) -> np.ndarray:
    """The daily draws of everyday spending with their cumulative sums moved and widened around the median of each
    day. The factors are fitted on all money leaving (everyday + known payments), so the widening also covers the
    error of the payments; the shift is a share of everyday spending, and known payments stay exactly as planned
    (`fixed` is accepted for the callers' symmetry and not used)."""
    if cal is None or cal.source == "none" or draws.shape[1] == 0:
        return draws
    cum = np.cumsum(draws, axis=1)
    med = np.median(cum, axis=0)
    shift, scale = cal.curve(draws.shape[1])
    new = med * (1 + shift) + scale * (cum - med)
    return np.diff(new, axis=1, prepend=0.0)


def needed_scale(y: float, med: float, lo: float, hi: float) -> float:
    """The widening of [lo, hi] around med that would just hold y."""
    if y >= med:
        return (y - med) / (hi - med) if hi > med else (0.0 if y == med else math.inf)
    return (med - y) / (med - lo) if med > lo else math.inf


def fit(rows: list[tuple], prior: Calibration | None = None, k: float = K) -> Calibration:
    """Factors from past origins: rows of (horizon, money that really left, the forecast's median, 10% and 90%
    quantiles of it, median of the everyday part alone) — everyday spending and known payments together, the shift
    measured in everyday spending. With a prior the factors are pulled to it by k origins."""
    prior = prior or Calibration()
    shift, scale = dict(prior.shift), dict(prior.scale)
    n_all = 0
    for h in HORIZONS:
        r = [x for x in rows if x[0] == h and x[5] > 0]
        n = len(r)
        if not n:
            continue
        n_all = max(n_all, n)
        w = n / (n + k) if prior.source != "none" else 1.0
        c = float(np.median([(y - med) / sp for _, y, med, _, _, sp in r]))
        shift[h] = w * c + (1 - w) * prior.shift[h]
        need = []
        for _, y, med, lo, hi, sp in r:
            m = med + shift[h] * sp
            need.append(min(needed_scale(y, m, m - (med - lo), m + (hi - med)), 10.0))
        q = min(1.0, math.ceil((n + 1) * LEVEL) / n)  # the finite-sample conformal quantile
        s = float(np.quantile(sorted(need), q))
        scale[h] = w * s + (1 - w) * prior.scale[h]
    source = "personal" if prior.source == "none" else ("personal+general" if n_all else prior.source)
    return Calibration(shift, scale, n_all, source)


GENERAL_FILE = Path(__file__).with_name("calibration_general.json")


def _load_general() -> dict[str, Calibration]:
    """General factors by method, found on synthetic lives by evaluation/calibrate.py (seeds apart from the ones the
    tables are scored on). Absent file: no general correction."""
    if not GENERAL_FILE.exists():
        return {}
    raw = json.loads(GENERAL_FILE.read_text())
    return {m: Calibration({int(h): v for h, v in c["shift"].items()}, {int(h): v for h, v in c["scale"].items()},
                           c["origins"], "general", c.get("version", VERSION), c.get("quality"))
            for m, c in raw.get("methods", {}).items()}


GENERAL: dict[str, Calibration] = _load_general()

# methods that only move the level of the base method by official macro facts keep the base method's factors
# (the backtest of task 8 measured them equal within noise: evaluation/results/2026-12-09-task8-external-*.md)
CALIBRATED_AS = {"ext_cpi": "oneoff_unc", "ext_fx": "oneoff_unc", "ext_both": "oneoff_unc"}


def general_for(method: str) -> Calibration | None:
    return GENERAL.get(method) or GENERAL.get(CALIBRATED_AS.get(method, ""))


def quality_of(method: str) -> dict | None:
    """What the backtest says about the method as the app runs it, for the API (ADR-0008): the error of the 30-day sum
    next to the old method's and how often the 80% band of the balance held the truth, on held-out synthetic lives.
    None when the method has no measured calibration."""
    cal = general_for(method)
    if not cal or not cal.quality:
        return None
    q = cal.quality
    return {"method": method, "version": cal.version, "source": q.get("source", "synthetic-backtest"),
            "origins": q.get("origins", cal.origins), "baseline": q.get("baseline"),
            "baselineWape30": round(q["baselineWape30"], 3), "wape30": round(q["wape30"], 3),
            "intervalCoverage": {str(h): round(v, 3) for h, v in q.get("intervalCoverage", {}).items()}}
