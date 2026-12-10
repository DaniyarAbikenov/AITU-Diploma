"""The final table of the forecast evaluation (task 10): long synthetic lives with a known truth.

One command reproduces evaluation/results/final-table.md (numpy's PCG64 gives the same lives on any computer):
    cd backend && python ../evaluation/synthetic_long.py --years 10

Methods: naive baselines, the old method of the app (weekday_90d), the new one (oneoff_unc) and both with the
general band calibration; the app runs calg:oneoff_unc. The lives use seeds 1000+, apart from the training lives of
the calibration (5000+). Tables: by horizon, by profile, by length of the visible history, and the paired difference
of the app against the old method with a 95% block-bootstrap interval.
"""
import argparse
import json
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "evaluation"))

import backtest as bt  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.engine import spend_models as sm  # noqa: E402
from history_length import visible  # noqa: E402

OLD, APP = "weekday_90d", "calg:" + sm.DEFAULT
METHODS = ["naive_mean_7d", "naive_mean_90d", OLD, sm.DEFAULT, "calg:" + OLD, APP]
LENGTHS = (30, 90, 365)
LABEL = {OLD: "weekday_90d (было в приложении)", APP: f"{APP} (сейчас в приложении)"}


def pc(v) -> str:
    return bt.pct(v).replace(".", ",")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--years", type=float, default=10.0)
    ap.add_argument("--lives", type=int, default=8)
    ap.add_argument("--step", type=int, default=14)
    ap.add_argument("--paths", type=int, default=500)
    ap.add_argument("--out", default=str(ROOT / "evaluation" / "results" / "final-table.md"))
    a = ap.parse_args()

    people = bt.synthetic_people(a.lives, a.years, seed0=1000)
    recs: dict[str, list] = defaultdict(list)
    for p in people:
        for m, r in bt.run(p, METHODS, a.step, a.paths).items():
            recs[m] += r
    total = {m: bt.summarize(recs[m]) for m in METHODS}
    by_prof = {m: {} for m in (OLD, APP)}
    for m in by_prof:
        groups = defaultdict(list)
        for r in recs[m]:
            groups[r["person"].rsplit("-", 1)[0]].append(r)
        by_prof[m] = {g: bt.summarize(v) for g, v in sorted(groups.items())}
    by_len = {}
    for L in LENGTHS:
        rl: dict[str, list] = defaultdict(list)
        for p in people:
            for m, r in bt.run(p, [OLD, APP], a.step * 2, a.paths, min_history=365, prepare=visible(L)).items():
                rl[m] += r
        by_len[L] = {m: bt.summarize(v) for m, v in rl.items()}
    diff = {h: bt.paired(recs[OLD], recs[APP], f"s{h}_abs", f"s{h}_y") for h in bt.HORIZONS}
    diff_b = {h: bt.paired(recs[OLD], recs[APP], f"b{h}_abs", f"b{h}_y") for h in bt.HORIZONS}

    n0 = total[APP]["origins"]
    lines = [
        "# Итоговая таблица качества прогноза", "",
        f"Синтетика с известной истиной: {a.lives} жизней по {a.years:g} лет (профили: "
        f"{', '.join(sorted({p.name.rsplit('-', 1)[0] for p in people}))}; seed 1000+, генератор "
        "`backend/app/parsers/synthetic_life.py`), начала прогноза каждые "
        f"{a.step} дней с 90-го дня жизни, {n0} начал, {a.paths} путей на начало. Версия модели приложения: "
        f"`{settings.model_version}`. Дата прогона: {date.today().isoformat()}.", "",
        f"Воспроизвести: `cd backend && python ../evaluation/synthetic_long.py --years {a.years:g}`.", "",
        "WAPE — ошибка медианы прогноза суммы повседневных трат за горизонт, доля от факта (сумма по всем началам); "
        "смещение < 0 — прогноз тратит меньше факта; покрытие — доля начал, где факт попал в полосу 10–90% "
        "(цель 80%): трат и того, что ушло со счетов (основа полосы баланса).", "",
        "## 1. Методы × горизонты", "",
        "| метод | WAPE 30 / 60 / 90 д | смещение 30 д | покрытие 80% трат 30 / 60 / 90 д | покрытие 80% баланса 30 / 60 / 90 д | CRPS 30 д | Winkler 80% 30 д |",
        "|---|---|---|---|---|---|---|"]
    for m in METHODS:
        s = total[m]
        lines.append(f"| {LABEL.get(m, m)} | {' / '.join(pc(s[f's{h}_wape']) for h in bt.HORIZONS)} | "
                     f"{bt.pct(s['s30_bias'], True).replace('.', ',')} | "
                     f"{' / '.join(pc(s[f's{h}_cov80']) for h in bt.HORIZONS)} | "
                     f"{' / '.join(pc(s[f'b{h}_cov80']) for h in bt.HORIZONS)} | {pc(s['s30_crps'])} | {pc(s['s30_wink80'])} |")
    lines += ["", "## 2. Разница «сейчас − было» (95% ДИ, блочный бутстрэп по началам; < 0 — стало лучше)", "",
              "| горизонт | ошибка суммы трат | ошибка того, что ушло со счетов |", "|---|---|---|"]
    for h in bt.HORIZONS:
        f = lambda d: f"{bt.pct(d[0], True)} ({bt.pct(d[1], True)} … {bt.pct(d[2], True)})".replace(".", ",")  # noqa: E731
        lines.append(f"| {h} д | {f(diff[h])} | {f(diff_b[h])} |")
    lines += ["", "## 3. По профилям", "",
              "| профиль | WAPE 30 д было → сейчас | покрытие 80% баланса 30 / 60 / 90 д было | сейчас | начал |", "|---|---|---|---|---|"]
    for g in by_prof[APP]:
        o, n = by_prof[OLD][g], by_prof[APP][g]
        lines.append(f"| {g} | {pc(o['s30_wape'])} → {pc(n['s30_wape'])} | {' / '.join(pc(o[f'b{h}_cov80']) for h in bt.HORIZONS)} | "
                     f"{' / '.join(pc(n[f'b{h}_cov80']) for h in bt.HORIZONS)} | {n['origins']} |")
    lines += ["", "## 4. По длине видимой истории (начала с 365-го дня, видны только последние L дней)", "",
              "| дней истории | WAPE 30 д было → сейчас | покрытие 80% трат 30 д было → сейчас | покрытие 80% баланса 30 д было → сейчас | начал |",
              "|---|---|---|---|---|"]
    for L, r in by_len.items():
        o, n = r[OLD], r[APP]
        lines.append(f"| {L} | {pc(o['s30_wape'])} → {pc(n['s30_wape'])} | {pc(o['s30_cov80'])} → {pc(n['s30_cov80'])} | "
                     f"{pc(o['b30_cov80'])} → {pc(n['b30_cov80'])} | {n['origins']} |")
    lines += ["", "Реальные данные (одна история владельца, около года, только агрегаты) — в "
              "`evaluation/results/README.md`, задача 7: WAPE 30 дней 25,7% → 24,6%, покрытие 80% баланса 30/60/90 "
              "дней 58/48/19% → 67/90/82%.", ""]
    out = Path(a.out)
    out.write_text("\n".join(lines))
    out.with_suffix(".json").write_text(json.dumps({"total": total, "by_profile": by_prof, "by_length": by_len,
                                                    "diff": diff, "diff_balance": diff_b}, ensure_ascii=False, indent=1,
                                                   default=str))
    print("saved:", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
