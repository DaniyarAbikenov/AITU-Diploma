"""Error by length of history, and the general model with a personal correction (task 9).

Every origin is scored with only the last L days of operations visible (L = 14, 30, 60, 90, 180), on the same
origins for every L (from day 180 of each life), so the rows differ only in how much history the method saw.

The general level (engine/hierarchy.py: everyday spending per tenge of income) and the weight k of w = n/(n+k) are
found on training lives (seed 5000+) and scored on the test lives (seed 1000+) and on the owner's DB copy; nothing
is tuned on the data it is scored on. Run from backend/:
    python ../evaluation/history_length.py [--email someone@example.com]
"""
import argparse
import json
import sys
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "evaluation"))

import backtest as bt  # noqa: E402
from app.engine import calibration as cb  # noqa: E402
from app.engine import hierarchy as hi  # noqa: E402
from app.engine import spend_models as sm  # noqa: E402

LENGTHS = (14, 30, 60, 90, 180)
KS = (7, 15, 30, 60, 120)
START = 180  # first origin of each life, the same for every L


def ratio_of(people: list[bt.Person]) -> float:
    """Everyday spending per tenge of income, median over the training lives (whole lives)."""
    out = []
    for p in people:
        s = sm.series(p.base.txs, p.end + timedelta(days=1), max_days=40_000)
        inc = sum(a for _, a in s.incomes)
        if inc > 0:
            out.append(float(s.values.sum()) / inc)
    return float(np.median(out))


def visible(days: int):
    def prepare(ctx):
        since = ctx.as_of - timedelta(days=days)
        return bt.plan_dated(replace(ctx, txs=[t for t in ctx.txs if t.on > since]))
    return prepare


def score(people, methods, lengths, step, paths) -> dict[int, dict[str, dict]]:
    out = {}
    for L in lengths:
        recs = {m: [] for m in methods}
        for p in people:
            r = bt.run(p, methods, step, paths, min_history=START, prepare=visible(L))
            for m in methods:
                recs[m] += r[m]
        out[L] = {m: bt.summarize(v) for m, v in recs.items()}
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--train", type=int, default=8)
    ap.add_argument("--test", type=int, default=8)
    ap.add_argument("--years", type=float, default=3.0)
    ap.add_argument("--step", type=int, default=14)
    ap.add_argument("--paths", type=int, default=300)
    ap.add_argument("--email", default="")
    a = ap.parse_args()

    train = bt.synthetic_people(a.train, a.years, seed0=5000)
    hi.PRIOR_RATIO = ratio_of(train)
    for k in KS:  # the hierarchy rides on oneoff_unc: the same band factors
        cb.GENERAL[f"hier_k{k}"] = cb.GENERAL["oneoff_unc"]
    pick = score(train, [f"hier_k{k}" for k in KS], (14, 30, 60), a.step, a.paths)
    k = min(KS, key=lambda k: np.mean([pick[L][f"hier_k{k}"]["s30_wape"] for L in pick]))
    print("ratio", round(hi.PRIOR_RATIO, 3), "k", k, {L: {m: round(v["s30_wape"], 3) for m, v in r.items()} for L, r in pick.items()})

    methods = ["oneoff_unc", "calg:oneoff_unc", f"hier_k{k}", f"calg:hier_k{k}"]
    tables = {"synthetic": score(bt.synthetic_people(a.test, a.years, seed0=1000), methods, LENGTHS, a.step, a.paths)}
    if a.email:
        tables["real"] = score([bt.real_person(a.email)], methods, LENGTHS, 7, a.paths)

    lines = ["# Ошибка по длине истории и общая модель с личной поправкой (задача 9)", "",
             f"Общий уровень: повседневные траты = {hi.PRIOR_RATIO:.3f} × доход (медиана {a.train} обучающих синтетических "
             f"жизней, seed 5000+); k = {k} выбран на них же по WAPE суммы за 30 дней при L = 14/30/60. "
             f"Проверка: {a.test} других синтетических жизней по {a.years:g} г." + (" и копия БД владельца (только агрегаты)." if a.email else "."),
             "Все начала — с 180-го дня жизни, видны только последние L дней операций. "
             f"Дата прогона: {date.today().isoformat()}.", ""]
    for name, t in tables.items():
        lines += [f"### {'Синтетика' if name == 'synthetic' else 'Реальные данные'}", "",
                  "| дней истории | метод | начал | WAPE 30 д | смещение 30 д | покрытие 80% трат 30 д | покрытие 80% баланса 30 д | WAPE 90 д |",
                  "|---|---|---|---|---|---|---|---|"]
        for L, r in t.items():
            for m, s in r.items():
                lines.append(f"| {L} | {m} | {s['origins']} | {s['s30_wape']:.1%} | {s['s30_bias']:+.1%} | {s['s30_cov80']:.1%} | "
                             f"{s['b30_cov80']:.1%} | {s.get('s90_wape', float('nan')):.1%} |")
        lines.append("")
    stamp = date.today().isoformat()
    md = ROOT / "evaluation" / "results" / f"{stamp}-task9-history-length.md"
    md.write_text("\n".join(lines))
    md.with_suffix(".json").write_text(json.dumps({"ratio": hi.PRIOR_RATIO, "k": k, "pick": pick, "tables": tables},
                                                  ensure_ascii=False, indent=1, default=str))
    print("saved:", md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
