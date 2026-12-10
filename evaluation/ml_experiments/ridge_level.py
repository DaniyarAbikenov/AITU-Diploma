"""Light ML experiment (task 9): a ridge regression that corrects the level of the app's method.

Only an experiment, not in the app: the synthetic WAPE of the 30-day sum stays above 25% after tasks 2-8, which is
the plan's condition for trying it. No new dependency: ridge by numpy.

Target: log(spent in the next 30 days / the method's expected 30-day sum). Features, all from the visible history:
log ratios of the last 7/30/60-day means to the 90-day one, coefficient of variation of the days, share of the
biggest day, log of income / spending over 90 days, month of the year (sin, cos), days since the last income.
Fitted on training lives (seed 5000+), scored on test lives (seed 1000+) and, if given, the owner's DB copy.
The corrected forecast multiplies every draw by exp(prediction); its bands then are the method's own, uncalibrated,
so the comparison that counts is the error of the median (WAPE) against calg:oneoff_unc. Run from backend/:
    python ../evaluation/ml_experiments/ridge_level.py [--email someone@example.com]
"""
import argparse
import json
import math
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "evaluation"))

import backtest as bt  # noqa: E402
from app.engine import spend_models as sm  # noqa: E402

BASE = "oneoff_unc"
LAMBDA = (0.1, 1.0, 10.0, 100.0)


def features(s) -> np.ndarray:
    v = s.tail(90)
    m90 = max(float(v.mean()), 1.0)
    def ratio(k):
        return math.log(max(float(s.tail(k).mean()), 1.0) / m90)
    inc = sum(a for d, a in s.incomes if d > s.as_of - timedelta(days=90))
    last_inc = max((d for d, _ in s.incomes), default=None)
    since = min((s.as_of - last_inc).days, 60) / 30 if last_inc else 2.0
    mo = 2 * math.pi * s.as_of.month / 12
    return np.array([1.0, ratio(7), ratio(30), ratio(60), float(v.std() / m90), float(v.max() / max(v.sum(), 1.0)),
                     math.log(max(inc, 1.0) / (m90 * 90)) if inc else 0.0, math.sin(mo), math.cos(mo), since])


def dataset(people, step: int) -> tuple[np.ndarray, np.ndarray]:
    X, y = [], []
    for p in people:
        origin = p.first + timedelta(days=bt.MIN_HISTORY)
        while origin + timedelta(days=30) <= p.end:
            s = sm.series(p.base.txs, origin)
            exp30 = float(sm.METHODS[BASE].fit(s).mean(sm.forecast_days(origin, 30)).sum())
            got = float(p.spent(origin, 30).sum())
            if exp30 > 0 and got > 0:
                X.append(features(s))
                y.append(math.log(got / exp30))
            origin += timedelta(days=step)
    return np.array(X), np.array(y)


def ridge(X, y, lam) -> np.ndarray:
    mu, sd = X[:, 1:].mean(axis=0), X[:, 1:].std(axis=0) + 1e-9
    Z = np.column_stack([np.ones(len(X)), (X[:, 1:] - mu) / sd])
    pen = lam * np.eye(Z.shape[1])
    pen[0, 0] = 0
    w = np.linalg.solve(Z.T @ Z + pen, Z.T @ y)
    return np.concatenate([[w[0] - (w[1:] * mu / sd).sum()], w[1:] / sd])


class RidgeFit:
    def __init__(self, s, w):
        self.base = sm.METHODS[BASE].fit(s)
        self.m = math.exp(float(features(s) @ w)) if s.n >= 30 else 1.0

    def mean(self, days):
        return self.base.mean(days) * self.m

    def draw(self, days, n, rng):
        return self.base.draw(days, n, rng) * self.m


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--train", type=int, default=8)
    ap.add_argument("--test", type=int, default=8)
    ap.add_argument("--years", type=float, default=4.0)
    ap.add_argument("--email", default="")
    a = ap.parse_args()

    train = bt.synthetic_people(a.train, a.years, seed0=5000)
    X, y = dataset(train, 7)
    # lambda by leave-one-life-out would need the life of each row; a time split of the training rows is enough here
    cut = int(len(X) * 0.75)
    lam = min(LAMBDA, key=lambda lam: float(np.mean(np.abs(X[cut:] @ ridge(X[:cut], y[:cut], lam) - y[cut:]))))
    w = ridge(X, y, lam)
    print("rows", len(X), "lambda", lam, "w", np.round(w, 3).tolist())
    sm.register(sm.Method("ml_ridge", lambda s: RidgeFit(s, w), "oneoff_unc × поправка гребневой регрессии (эксперимент)"))

    methods = ["weekday_90d", BASE, "calg:" + BASE, "ml_ridge"]
    out = {"lambda": lam, "weights": w.tolist(), "rows": len(X)}
    sets = {"synthetic": bt.synthetic_people(a.test, a.years, seed0=1000)}
    if a.email:
        sets["real"] = [bt.real_person(a.email)]
    lines = ["# Лёгкое ML: гребневая регрессия поверх oneoff_unc (эксперимент, задача 9)", "",
             f"Обучение: {a.train} синтетических жизней × {a.years:g} г. (seed 5000+), {len(X)} начал, λ = {lam}. "
             f"Дата прогона: {date.today().isoformat()}.", "",
             "| данные | метод | начал | WAPE 30 д | смещение 30 д | WAPE 90 д | покрытие 80% трат 30 д |", "|---|---|---|---|---|---|---|"]
    for name, people in sets.items():
        recs = {m: [] for m in methods}
        for p in people:
            r = bt.run(p, methods, 7, 300)
            for m in methods:
                recs[m] += r[m]
        out[name] = {}
        for m in methods:
            s = bt.summarize(recs[m])
            out[name][m] = s
            lines.append(f"| {name} | {m} | {s['origins']} | {s['s30_wape']:.1%} | {s['s30_bias']:+.1%} | {s['s90_wape']:.1%} | {s['s30_cov80']:.1%} |")
        d = bt.paired(recs["calg:" + BASE], recs["ml_ridge"]) if hasattr(bt, "paired") else None
        if d:
            out[name]["diff_vs_calg"] = d
    lines += ["", "Разница ml_ridge − calg:oneoff_unc по ошибке суммы за 30 дней (95% ДИ):", ""]
    for name in sets:
        d = out[name].get("diff_vs_calg")
        if d:
            lines.append(f"- {name}: {bt.pct(d[0], True)} ({bt.pct(d[1], True)} … {bt.pct(d[2], True)})")
    md = ROOT / "evaluation" / "results" / f"{date.today().isoformat()}-task9-ml-ridge.md"
    md.write_text("\n".join(lines) + "\n")
    md.with_suffix(".json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
    print("saved:", md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
