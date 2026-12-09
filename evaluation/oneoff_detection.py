"""Precision and recall of the one-off purchase detector (engine/outliers.py) on synthetic lives with known one-offs.

"easy": one-offs at their own rare merchant, 12-45 days of spending; "hard": 4-40 days, 40% of them bought at an
everyday merchant of the category (as a laptop bought on a marketplace). Run from backend/:
    python ../evaluation/oneoff_detection.py
"""
import dataclasses
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.engine import outliers as ol  # noqa: E402
from app.engine import spend_models as sm  # noqa: E402
from app.parsers import synthetic_life as sl  # noqa: E402

RULES = {"oneoff_k5": ol.Rule(5, .15, 2), "oneoff_k3": ol.Rule(3, .1, 2), "oneoff_k8": ol.Rule(8, .25, 2),
         "oneoff_anymerchant": ol.Rule(5, .15, 10 ** 6)}
VARIANTS = {"easy": {}, "hard": {"oneoff_size": (4, 40), "oneoff_common": 0.4}}


def main() -> None:
    out = {}
    lines = ["| синтетика | правило | precision | recall | найдено верно | ложные | пропущено |", "|---|---|---|---|---|---|---|"]
    for variant, kw in VARIANTS.items():
        for rname, rule in RULES.items():
            tp = fp = fn = 0
            for i, prof in enumerate(list(sl.PROFILES) * 2):
                life = sl.generate(dataclasses.replace(sl.PROFILES[prof], **kw), date(2022, 12, 1), date(2026, 11, 30), 1000 + i)
                s = sm.series(life.txs, date(2026, 12, 1), max_days=4000)
                found = {(e.on, e.merchant, e.amount) for e in ol.detect(s, rule)}
                truth = {(e.on, e.merchant, e.amount) for e in life.truth.oneoffs}
                tp, fp, fn = tp + len(found & truth), fp + len(found - truth), fn + len(truth - found)
            r = {"precision": tp / max(tp + fp, 1), "recall": tp / max(tp + fn, 1), "tp": tp, "fp": fp, "fn": fn}
            out[f"{variant}/{rname}"] = r
            lines.append(f"| {variant} | {rname} | {r['precision']:.2f} | {r['recall']:.2f} | {tp} | {fp} | {fn} |")
    print("\n".join(lines))
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
