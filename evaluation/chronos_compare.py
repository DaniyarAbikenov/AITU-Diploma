"""Chronos-2 (Amazon, Apache 2.0) against the methods of the app, on the same people and the same origins.

An experiment, not a part of the product: torch and chronos-forecasting are NOT in the backend requirements, and the
weights are downloaded and run locally (nothing about a person leaves the machine). Needs, besides the backend's:
    pip install chronos-forecasting        # brings torch
Everything else is as in evaluation/real_backtest.py (read-only database, people made anonymous in memory, only
pooled numbers printed, nothing when fewer than 5 people). Run from backend/:
    python ../evaluation/chronos_compare.py [--synthetic N] [--save FILE]

Chronos-2 gives quantiles of each day, not paths, so a sum over 30/60/90 days has no exact distribution. Two bounds are
scored, and the truth of a real model lies between them:
  chronos2_indep: the days are independent (draws by the inverse of each day's quantile function): the band of a sum
                  is too narrow when the level of spending moves together over weeks;
  chronos2_comon: the days move together (one quantile level for all days of a path): the band is too wide.
The median of a sum, which WAPE and bias use, is comparable only for chronos2_indep: with days moving together the
median of the sum is the sum of the daily medians, which is below the mean of a skewed spending, so for chronos2_comon
read the band (width, coverage) and nothing else.
"""
from __future__ import annotations

import argparse
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "evaluation"))

import backtest as bt  # noqa: E402
import real_backtest as rb  # noqa: E402

from app.domain import spend_models as sm  # noqa: E402

CONTEXT_DAYS = 365
LEVELS = [round(x, 2) for x in np.arange(0.05, 0.951, 0.05)]  # 19 quantile levels
MODEL = "amazon/chronos-2"
_PIPE = None


def pipeline():
    global _PIPE
    if _PIPE is None:
        from chronos import Chronos2Pipeline

        _PIPE = Chronos2Pipeline.from_pretrained(MODEL, device_map="cpu")
    return _PIPE


def _quantiles(values: np.ndarray, days: int) -> np.ndarray:
    """(days, levels) quantiles of the next `days` days of everyday spending, never below 0."""
    import torch

    ctx = torch.tensor(values[-CONTEXT_DAYS:], dtype=torch.float32)
    q, _ = pipeline().predict_quantiles([ctx], prediction_length=days, quantile_levels=LEVELS)
    return np.maximum(q[0][0].numpy().astype(float), 0.0)


class ChronosFit(sm.Fit):
    def __init__(self, series: sm.Series, together: bool):
        self.values, self.together = series.values, together
        self._q: np.ndarray | None = None
        self._days = 0

    def _get(self, days: int) -> np.ndarray:
        if self._q is None or self._days < days:
            self._q, self._days = _quantiles(self.values, days), days
        return self._q[:days]

    def mean(self, days) -> np.ndarray:
        return self._get(len(days)).mean(axis=1)  # the average of an even grid of quantiles is the mean

    def draw(self, days, n: int, rng: np.random.Generator) -> np.ndarray:
        q = self._get(len(days))
        # ends of the grid: 0 and 1 are put a step beyond the first and last level (spending is not below 0)
        lo, hi = np.maximum(q[:, 0] - (q[:, 1] - q[:, 0]), 0.0), q[:, -1] + (q[:, -1] - q[:, -2])
        grid = np.concatenate([[0.0], LEVELS, [1.0]])
        u = rng.random(n) if self.together else None
        out = np.empty((n, len(days)))
        for i in range(len(days)):
            ui = u if self.together else rng.random(n)
            out[:, i] = np.interp(ui, grid, np.concatenate([[lo[i]], q[i], [hi[i]]]))
        return out


for _name, _together, _note in (
        ("chronos2_indep", False, "Chronos-2, дни независимы (полоса суммы занижена)"),
        ("chronos2_comon", True, "Chronos-2, дни движутся вместе: смотреть только на полосу (завышена); медиана суммы занижена по построению, WAPE и смещение этой строки не сравнивать")):
    sm.register(sm.Method(_name, lambda s, t=_together: ChronosFit(s, t), _note))

NAMES = ["chronos2_indep", "chronos2_comon"]
METHODS = rb.METHODS + NAMES


def timing(contexts, paths: int, repeat: int = 8) -> list[str]:
    """Milliseconds for one forecast of 90 days with `paths` paths, by method (the first origins of the first person)."""
    person = bt.Person("t", rb.anonymize(contexts[0], np.random.default_rng(0))[0])
    origins = [person.first + timedelta(days=bt.MIN_HISTORY + 7 * k) for k in range(repeat)]
    rows = []
    for m in METHODS:
        kind, _, base = m.rpartition(":")
        t0 = time.perf_counter()
        for o in origins:
            bt.predict(bt.at(person.base, o), base, 90, paths, o.toordinal())
        rows.append(f"| {m} | {(time.perf_counter() - t0) / len(origins) * 1000:.0f} |")
    return ["", "### Время одного прогноза на 90 дней (CPU, мс; без личной калибровки)", "", "| метод | мс |", "|---|---|"] + rows


def model_info() -> str:
    p = pipeline()
    n = sum(x.numel() for x in p.model.parameters()) / 1e6
    return f"Модель {MODEL}: {n:.0f} млн параметров, вес в float32 около {n * 4 / 1000:.2f} ГБ."


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--step", type=int, default=7)
    ap.add_argument("--paths", type=int, default=1000)
    ap.add_argument("--min-people", type=int, default=rb.MIN_PEOPLE)
    ap.add_argument("--synthetic", type=int, metavar="N", help="synthetic lives instead of the database (a trial run)")
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--save", metavar="FILE")
    a = ap.parse_args(argv)
    if a.synthetic:
        contexts = [p.base for p in bt.synthetic_people(a.synthetic, years=1.0)]
        left = {"users": len(contexts), "no_data": 0, "short": 0}
    else:
        from app.core.db import SessionLocal

        with SessionLocal() as db:
            contexts, left = rb.load_contexts(db)
    records = rb.run_all(contexts, a.step, a.paths, a.seed, METHODS)
    text = rb.report(records, left, a.step, a.min_people, METHODS)
    if not text.startswith("Недостаточно"):
        text += "\n" + bt.diff_table(records, METHODS, base=f"calg:{sm.DEFAULT}").replace(
            f"Разница с {sm.BASELINE}", f"Разница с calg:{sm.DEFAULT}")
        text += "\n" + "\n".join(timing(contexts, a.paths)) + "\n\n" + model_info()
    print(text)
    if a.save:
        Path(a.save).write_text(f"# Chronos-2 против метода приложения (обезличено)\n\nДата прогона: "
                                f"{date.today().isoformat()}.\n\n{text}\n")


if __name__ == "__main__":
    main()
