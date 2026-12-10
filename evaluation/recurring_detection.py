"""Regular payments found in the history (engine/recurring.py) against the schedules a synthetic life really has.

At origins every 28 days a life's history up to t is read; a found payment is right when its merchant is a schedule
of the life still running at t. Recall counts the schedules running at t that have at least three past charges
(a monthly payment cannot be told before that). The date check: of the real charges in the next 90 days of the found
schedules, the share the forecast puts within +-2 days. And the paired comparison of the balance forecast with the
plan of today (extras spread evenly), the extras on their day, and the plan rebuilt from the history at each t.
Run from backend/:
    python ../evaluation/recurring_detection.py                     # synthetic
    python ../evaluation/recurring_detection.py --email you@...     # the paired comparison on a COPY of the data
"""
import argparse
import json
import sys
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "evaluation"))

import backtest as bt  # noqa: E402
from app.engine import recurring as rc  # noqa: E402


def detection(people) -> dict:
    tp = fp = fn = 0
    hits = total = 0
    for p in people:
        sch = {s.merchant: s for s in p.truth.schedules}
        t = p.first + timedelta(days=120)
        while t + timedelta(days=90) <= p.end:
            found = {f.merchant: f for f in rc.detect(p.base.txs, t)}
            running = {m for m, s in sch.items() if s.start <= t <= s.end and sum(d <= t for d in s.dates) >= (2 if s.yearly else 3)}
            tp += len(set(found) & running)
            fp += len(set(found) - set(sch))
            fn += len(running - set(found))
            for m, f in found.items():
                if m not in sch:
                    continue
                real = [d for d in sch[m].dates if t < d <= t + timedelta(days=90)]
                guess, d = [], f.next_on(t)
                while d <= t + timedelta(days=92):
                    guess.append(d)
                    d = f.next_on(d)
                for r in real:
                    total += 1
                    hits += any(abs((r - g).days) <= 2 for g in guess)
            t += timedelta(days=28)
    return {"precision": tp / max(tp + fp, 1), "recall": tp / max(tp + fn, 1), "date_within_2d": hits / max(total, 1),
            "tp": tp, "fp": fp, "fn": fn, "charges": total}


def paired_plans(people, step: int, paths: int) -> dict:
    out = {}
    recs = {}
    for plan, prep in bt.PLANS.items():
        recs[plan] = [r for p in people for r in bt.run(p, [bt.sm.BASELINE], step, paths, prepare=prep)[bt.sm.BASELINE]]
        out[plan] = bt.summarize(recs[plan])
    for plan in ("dated", "detected"):
        for key, norm in (("p_abs", "p_y"), ("b30_abs", "b30_y"), ("b90_abs", "b90_y")):
            out[f"{plan}-vs-today/{key}"] = bt.paired(recs["today"], recs[plan], key, norm)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--email")
    ap.add_argument("--synthetic", type=int, default=8)
    ap.add_argument("--years", type=float, default=4)
    ap.add_argument("--step", type=int, default=7)
    ap.add_argument("--paths", type=int, default=1000)
    ap.add_argument("--json")
    a = ap.parse_args()
    if a.email:
        people = [bt.real_person(a.email)]
        result = {"paired": paired_plans(people, a.step, a.paths)}
    else:
        people = bt.synthetic_people(a.synthetic, a.years)
        result = {"detection": detection(people), "paired": paired_plans(people, a.step, a.paths)}
        print("detection:", {k: round(v, 3) if isinstance(v, float) else v for k, v in result["detection"].items()})
    for k, v in result["paired"].items():
        if "/" in k:
            print(k, " ".join(bt.pct(x, True) for x in v))
        else:
            print(k, "path", bt.pct(v.get("path_wape")), "b30", bt.pct(v.get("b30_wape")), "b90", bt.pct(v.get("b90_wape")),
                  "bias90", bt.pct(v.get("b90_bias"), True), "cov90", bt.pct(v.get("b90_cov80")))
    if a.json:
        Path(a.json).write_text(json.dumps(result, indent=1, default=float))


if __name__ == "__main__":
    main()
