"""Where does the underestimate of spending sit? Bias of the forecast split by what the real window held.

The real-users backtest (evaluation/real_backtest.py) found every method spending less than was spent (bias -10...-15%).
This splits the same origins in groups and prints, for each group, only pooled numbers:
  * by the window: did one purchase make up more than a quarter of the everyday spending of the next h days, or not.
    Bias in the windows with a big purchase is luck that no level can follow (the fix would be the upper end of the
    band); bias in the others is a level that moves up (the fix would be the centre);
  * by the age of the history at the origin: the first months of a person show the least of the real spending;
  * by the month of the origin: a history of a few months cannot know the season (the end-of-year spending), so a
    window that falls into it is spent more than the last three months suggest. Pooled over people, whole months only.
Same rules as the rest: read-only, people anonymous in memory, a group with fewer than 3 people or 15 origins is not
printed, no dates and no labels of people. Run from backend/:
    python ../evaluation/bias_split.py [--synthetic N] [--save FILE]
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

import backtest as bt  # noqa: E402
import real_backtest as rb  # noqa: E402

from app.domain import spend_models as sm  # noqa: E402

BIG_SHARE = 0.25  # one purchase above this share of the window's everyday spending makes it a "big" window
AGE_BINS = ((0, 150, "до 150 дн."), (150, 300, "150–300 дн."), (300, 10 ** 6, "от 300 дн."))
MIN_PEOPLE, MIN_ORIGINS = 3, 15
HORIZONS = (30, 90)
FOCUS = (sm.BASELINE, f"calg:{sm.DEFAULT}")


def window_is_big(person: bt.Person, origin: date, days: int) -> bool | None:
    """True when one everyday purchase of the next `days` days is more than BIG_SHARE of their sum; None: nothing spent."""
    amounts = [-t.amount for t in person.base.txs if origin < t.on <= origin + timedelta(days=days) and sm.is_everyday(t)]
    total = sum(a for a in amounts if a > 0)
    if total <= 0:
        return None
    return max(amounts) / total > BIG_SHARE


def enrich(person: bt.Person, records: list[dict]) -> list[dict]:
    out = []
    for r in records:
        origin = date.fromisoformat(r["origin"])
        out.append({**r, "age": (origin - person.first).days, "month": origin.strftime("%Y-%m"),
                    **{f"big{h}": window_is_big(person, origin, h) for h in HORIZONS}})
    return out


def line(rows: list[dict], h: int) -> str | None:
    rows = [r for r in rows if f"s{h}_y" in r]
    if len({r["person"] for r in rows}) < MIN_PEOPLE or len(rows) < MIN_ORIGINS:
        return None
    y = sum(r[f"s{h}_y"] for r in rows) or float("nan")
    return (f"{len(rows)} | {bt.pct(sum(r[f's{h}_err'] for r in rows) / y, True)} | "
            f"{bt.pct(sum(r[f's{h}_abs'] for r in rows) / y)} | {bt.pct(sum(r[f's{h}_cov80'] for r in rows) / len(rows))}")


def split_report(by_method: dict[str, list[dict]]) -> str:
    out = []
    for h in HORIZONS:
        out += ["", f"### Смещение суммы трат за {h} дней по группам стартов", "",
                "| метод | группа | стартов | смещение | WAPE | покрытие 80% |", "|---|---|---|---|---|---|"]
        for m in FOCUS:
            rows = by_method[m]
            groups = [("все старты", rows),
                      ("в окне была крупная покупка", [r for r in rows if r[f"big{h}"] is True]),
                      ("в окне без крупной покупки", [r for r in rows if r[f"big{h}"] is False])]
            groups += [(f"история {label}", [r for r in rows if lo <= r["age"] < hi]) for lo, hi, label in AGE_BINS]
            groups += [(f"старт в {mo}", [r for r in rows if r["month"] == mo]) for mo in sorted({r["month"] for r in rows})]
            for name, g in groups:
                cells = line(g, h)
                out.append(f"| {m} | {name} | {cells or 'мало данных | — | — | —'} |")
    out += ["", f"Крупная покупка: больше {BIG_SHARE * 100:.0f}% всех обычных трат окна. Смещение < 0: прогноз потратил "
            "меньше, чем потратили. Группа показывается, если в ней от 3 человек и от 15 стартов."]
    return "\n".join(out)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--step", type=int, default=7)
    ap.add_argument("--paths", type=int, default=1000)
    ap.add_argument("--synthetic", type=int, metavar="N")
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
    rng = np.random.default_rng(a.seed)
    people = [rb.anonymous_person(contexts[i], f"p{n}", rng) for n, i in enumerate(rng.permutation(len(contexts)))]
    by_method: dict[str, list[dict]] = {m: [] for m in FOCUS}
    for p in people:
        got = bt.run(p, list(FOCUS), a.step, a.paths, prepare=bt.plan_dated)
        for m in FOCUS:
            by_method[m] += enrich(p, got[m])
    n_people = len({r["person"] for r in by_method[FOCUS[0]]})
    if n_people < rb.MIN_PEOPLE or len(by_method[FOCUS[0]]) < rb.MIN_ORIGINS:
        text = f"Недостаточно данных для безопасного отчёта: людей {n_people}. Ничего не выводится."
    else:
        text = f"Людей: {n_people} из {left['users']}, стартов: {len(by_method[FOCUS[0]])}, шаг {a.step} дн." + split_report(by_method)
    print(text)
    if a.save:
        Path(a.save).write_text(f"# Где сидит смещение (обезличено)\n\nДата прогона: {date.today().isoformat()}.\n\n{text}\n")


if __name__ == "__main__":
    main()
