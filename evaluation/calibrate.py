"""General band calibration (engine/calibration.py) found on synthetic lives.

The lives here use seeds apart from the ones the backtest tables are scored on (seed 5000+ against 1000+), so the
general factors are never checked on the data they were fitted on. Writes backend/app/engine/calibration_general.json.
Run from backend/:
    python ../evaluation/calibrate.py --methods weekday_90d,oneoff_unc
"""
import argparse
import json
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "evaluation"))

import backtest as bt  # noqa: E402
from app.engine import calibration as cb  # noqa: E402


def rows_of(person: bt.Person, method: str, step: int, paths: int) -> list[tuple]:
    out = []
    origin = person.first + timedelta(days=bt.MIN_HISTORY)
    while origin + timedelta(days=cb.HORIZONS[0]) <= person.end:
        ctx = bt.plan_dated(bt.at(person.base, origin))
        draws, _ = bt.predict(ctx, method, cb.HORIZONS[-1], paths, origin.toordinal())
        out += bt.outflow_rows(person, origin, draws, bt.fixed_outflow(ctx, cb.HORIZONS[-1]))
        origin += timedelta(days=step)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--methods", default="weekday_90d")
    ap.add_argument("--lives", type=int, default=8)
    ap.add_argument("--years", type=float, default=4)
    ap.add_argument("--step", type=int, default=7)
    ap.add_argument("--paths", type=int, default=1000)
    a = ap.parse_args()
    people = bt.synthetic_people(a.lives, a.years, seed0=5000)
    current = json.loads(cb.GENERAL_FILE.read_text()) if cb.GENERAL_FILE.exists() else {"methods": {}}
    test = bt.synthetic_people(a.lives, a.years)  # the seeds the tables are scored on
    base_runs = [bt.run(p, [bt.sm.BASELINE], a.step, a.paths) for p in test]
    base = bt.summarize([r for x in base_runs for r in x[bt.sm.BASELINE]])
    for m in a.methods.split(","):
        rows = [r for p in people for r in rows_of(p, m, a.step, a.paths)]
        c = cb.fit(rows)
        c.source = "general"
        cb.GENERAL[m] = c
        got = bt.summarize([r for p in test for r in bt.run(p, [f"calg:{m}"], a.step, a.paths)[f"calg:{m}"]])
        quality = {"baseline": bt.sm.BASELINE, "baselineWape30": base["s30_wape"], "wape30": got["s30_wape"],
                   "intervalCoverage": {str(h): got[f"b{h}_cov80"] for h in cb.HORIZONS},
                   "spendCoverage": {str(h): got[f"s{h}_cov80"] for h in cb.HORIZONS},
                   "origins": got["origins"], "source": "synthetic-backtest"}
        current["methods"][m] = {"shift": c.shift, "scale": c.scale, "origins": c.origins, "version": cb.VERSION,
                                 "quality": quality}
        print(m, {h: round(c.shift[h], 3) for h in cb.HORIZONS}, {h: round(c.scale[h], 3) for h in cb.HORIZONS},
              "test:", {k: (round(v, 3) if isinstance(v, float) else v) for k, v in quality.items() if k != "intervalCoverage"},
              {h: round(v, 3) for h, v in quality["intervalCoverage"].items()})
    current.update({"version": cb.VERSION, "fitted_on": f"синтетика: {a.lives} жизней × {a.years:g} г., seed 5000+, шаг {a.step} д",
                    "date": date.today().isoformat()})
    cb.GENERAL_FILE.write_text(json.dumps(current, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
