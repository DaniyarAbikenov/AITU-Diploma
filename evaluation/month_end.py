"""Backtest of the card "Расходы до конца месяца" (engine/forecast.month_end) on synthetic lives.

On day `--day` of every month with enough history before it, the card is built as the app would have built it then,
and its median and 10-90 % band are compared with what the month really cost (services/analytics rules: Tx.spent).
Three ways of drawing the rest of the month's everyday spending:
  * history  — no stated needs (the default for most users);
  * stated-before — stated daily needs taken as one number a day (the code before the fix: a band of zero width);
  * stated-after — stated daily needs with enough history: drawn from the history (engine/forecast.real_spending).
The stated figure is the person's average everyday spending of the last 30 days times `--stated-share`.

Run from backend/ (only aggregate numbers are printed):
    python ../evaluation/month_end.py --synthetic 8 --years 3
"""
from __future__ import annotations

import argparse
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "evaluation"))

import backtest as B  # noqa: E402
from app.domain import forecast as fc  # noqa: E402
from app.domain import spend_models as sm  # noqa: E402
from app.domain.months import add_months, month_key  # noqa: E402


def month_spent(txs, key: str) -> float:
    return sum(t.spent for t in txs if month_key(t.on) == key)


def stated_daily(ctx, share: float) -> float:
    s = sm.series(ctx.txs, ctx.as_of)
    v = s.values[-30:] if len(s.values) else np.zeros(1)
    return float(v.mean()) * share


def run(people, day: int, share: float, paths: int) -> dict[str, dict]:
    old_basis = fc.real_spending
    out: dict[str, list] = {"history": [], "stated-before": [], "stated-after": []}
    for p in people:
        origin = add_months(p.first.replace(day=1), 4).replace(day=day)
        while origin.replace(day=28) + timedelta(days=4) <= p.end:
            if (origin - p.first).days >= B.MIN_HISTORY:
                y = month_spent(p.base.txs, month_key(origin))
                ctx = B.at(p.base, origin)
                stated = stated_daily(ctx, share)
                for name in out:
                    c = B.at(p.base, origin, None if name == "history" else stated)
                    fc.real_spending = (lambda x: x) if name == "stated-before" else old_basis
                    try:
                        me = fc.month_end(c, user_id=1, n=paths)
                    finally:
                        fc.real_spending = old_basis
                    out[name].append((y, me.median, me.low, me.high, me.naive))
            origin = add_months(origin.replace(day=1), 1).replace(day=day)
    res = {}
    for name, rows in out.items():
        a = np.array(rows)
        y, med, lo, hi, naive = a.T
        res[name] = {"origins": len(a), "coverage_10_90": float(((lo <= y) & (y <= hi)).mean()),
                     "wape_median": float(np.abs(med - y).sum() / np.abs(y).sum()),
                     "bias_median": float((med - y).sum() / np.abs(y).sum()),
                     "width_rel": float(((hi - lo) / np.maximum(med, 1)).mean()),
                     "wape_naive": float(np.abs(naive - y).sum() / np.abs(y).sum())}
    return res


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--synthetic", type=int, default=8)
    ap.add_argument("--years", type=float, default=3.0)
    ap.add_argument("--day", type=int, default=10)
    ap.add_argument("--stated-share", type=float, default=1.0)
    ap.add_argument("--paths", type=int, default=1000)
    a = ap.parse_args(argv)
    people = B.synthetic_people(a.synthetic, a.years, end=date(2026, 11, 30))
    res = run(people, a.day, a.stated_share, a.paths)
    print(f"day {a.day}, stated share {a.stated_share}, {a.synthetic} lives x {a.years} y")
    print(f"{'variant':15} {'origins':>7} {'cover10-90':>10} {'WAPE med':>9} {'bias':>7} {'width':>7} {'WAPE naive':>10}")
    for name, r in res.items():
        print(f"{name:15} {r['origins']:7d} {r['coverage_10_90']:10.3f} {r['wape_median']:9.3f} {r['bias_median']:7.3f} "
              f"{r['width_rel']:7.3f} {r['wape_naive']:10.3f}")


if __name__ == "__main__":
    main()
