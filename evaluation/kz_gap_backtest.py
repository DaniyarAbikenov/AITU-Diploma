"""Is the 30/60/90-day cash-gap probability of the app calibrated on the synthetic Kazakhstan lives? (research material)

Lives come from parsers/synthetic_kz.py (events by chance, so job losses, big purchases, illnesses and missed payments
are in the future of some origins and unknown to the forecast). For every origin the app's own engine (domain/montecarlo)
sees the operations up to the origin, today's payments and the incomes seen so far, and the money at the origin; it gives
P(gap by h days). The label is the generator's: the money is below zero on any day of the h days.
Money = the current account plus the savings behind it (a gap is when it is all gone), which is opening + the sum of the
operations. Measured: Brier score against the constant base rate (what a forecast with no information gets), reliability
by deciles, the mean forecast against the actual rate, per profile.

    cd backend && DATABASE_URL=sqlite:// python ../evaluation/kz_gap_backtest.py [lives] [paths] [--save LABEL]
        [--calendar-pay] [--late-pay]

--calendar-pay: the forecast waits for a salary on its calendar date even when it is a day off (as before the rule of
domain/workdays). --late-pay: the employers of the lives break the rule and pay after the weekend, not before it (the
generator itself pays before it, so without this flag the rule is right by construction)."""
import sys
import time
from collections import defaultdict
from dataclasses import replace
from datetime import date, timedelta
from multiprocessing import Pool
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "evaluation")]
import backtest as bt  # noqa: E402
from app.domain import montecarlo as mc  # noqa: E402
from app.domain.context import Context, Ob  # noqa: E402
from app.domain.income_model import monthly_payout  # noqa: E402
from app.domain.months import month_key  # noqa: E402
from app.domain.safe_to_spend import monthly_date  # noqa: E402
from app.parsers import synthetic_kz as kz  # noqa: E402

LIVES = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 60
PATHS = int(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2].isdigit() else 400
SEED0, YEARS, STEP, MIN_HISTORY, H = 70_000, 3, 30, 180, 90
FIXED = ("rent", "utility", "credit", "installment")
CALENDAR_PAY, LATE_PAY = "--calendar-pay" in sys.argv, "--late-pay" in sys.argv
DAYS = {"ТОО «Альфа» — зарплата": 5, "ТОО «Альфа» — аванс": 20, "Стипендия и подработка": 25}
REGIONS = ("rk", "almaty", "astana", "south", "mangistau")


def plan(life, t):
    last = {}
    for x in life.txs:
        if x.on <= t and x.amount < 0:
            last[x.merchant] = -x.amount
    return [Ob(s.merchant, s.kind, last.get(s.merchant, s.amount), s.day, f"{s.end.year}-{s.end.month:02d}")
            for s in life.truth.schedules
            if s.kind in FIXED and s.start <= t and not (s.kind in ("installment", "credit") and s.end <= t)]


def incomes(life, t):
    """What a person would have entered by day t: the incomes seen in the last 100 days, each at its last amount and day."""
    seen = [x for x in life.txs if x.category == "income" and t - timedelta(days=100) < x.on <= t]
    last = {x.merchant: x for x in seen}
    if all(m in DAYS for m in last) and last:
        return [replace(monthly_payout(m, x.amount, DAYS[m], True, True), before_day_off=m.startswith("ТОО") and not CALENDAR_PAY)
                for m, x in last.items()]
    if not last:
        return []
    if any(m in ("Пенсионные выплаты", "Пособие по потере работы") for m in last):
        return [monthly_payout(m, x.amount, x.on.day, True, True) for m, x in last.items()]
    total = defaultdict(float)
    for x in life.txs:
        if x.category == "income" and x.on <= t:
            total[month_key(x.on)] += x.amount
    v = [total[k] for k in sorted(total) if k < month_key(t)][-6:] or [0.0]
    return [monthly_payout("irregular", float(np.mean(v)), 15, True, True, max(1.0, min(v)), max(v))]


def late_pay(txs):
    """The same operations with a salary due on a weekend paid on the Monday after it. One the generator has already
    delayed stays where it is."""
    def moved(x):
        if x.category != "income" or not x.merchant.startswith("ТОО"):
            return x
        due = monthly_date(x.on.year, x.on.month, DAYS[x.merchant])
        k = due.weekday() - 4  # Saturday 1, Sunday 2
        return replace(x, on=due + timedelta(days=3 - k)) if k > 0 and x.on == due - timedelta(days=k) else x
    return sorted(map(moved, txs), key=lambda x: x.on)


def one(i):
    profile, region = kz.PROFILES[i % len(kz.PROFILES)], REGIONS[i // len(kz.PROFILES) % len(REGIONS)]
    end = date(2026, 11, 30)
    start = end - timedelta(days=int(365.25 * YEARS))
    k = kz.generate_kz(profile, region, start, end, SEED0 + i)
    if LATE_PAY:
        moved = late_pay(k.txs)
        k = replace(k, life=replace(k.life, txs=moved))
    life = k.life
    net = np.zeros((end - start).days + 1)
    for t in k.txs:
        net[(t.on - start).days] += t.amount
    total = k.opening + np.cumsum(net)
    rows = []
    macro = bt.synthetic_macro()
    for n in range(MIN_HISTORY, len(total) - H, STEP):
        t = start + timedelta(days=n)
        base = Context(as_of=t, balance=0, obligations=plan(life, t), incomes=[], txs=life.txs, cat_names={}, cat_fx={}, macro=macro)
        ctx = bt.plan_dated(bt.at(base, t))
        ctx = replace(ctx, payouts=incomes(life, t), balance=float(total[n - 1]))
        paths = mc.simulate(ctx, H, PATHS, i * 100003 + t.toordinal())
        row = {"profile": profile, "region": region, "pos": bool(total[n - 1] > 0)}
        for h in kz.CONFIG["horizons_days"]:
            row[f"p{h}"] = float((paths[:, 1:h + 1].min(axis=1) < 0).mean())
            row[f"y{h}"] = int(total[n:n + h].min() < 0)
        rows.append(row)
    return rows


def summarize(rows):
    out = {}
    for h in kz.CONFIG["horizons_days"]:
        p, y = np.array([r[f"p{h}"] for r in rows]), np.array([r[f"y{h}"] for r in rows])
        base = y.mean()
        brier = float(np.mean((p - y) ** 2))
        ref = float(np.mean((base - y) ** 2))
        bins = np.minimum((p * 10).astype(int), 9)
        rel = [(int(b), int((bins == b).sum()), float(p[bins == b].mean()), float(y[bins == b].mean())) for b in range(10) if (bins == b).any()]
        out[h] = {"n": len(y), "actual": float(base), "mean_forecast": float(p.mean()), "brier": brier, "brier_base_rate": ref,
                  "skill": 1 - brier / ref if ref else float("nan"), "reliability": rel}
    return out


def main():
    t0 = time.time()
    with Pool() as pool:
        rows = [r for part in pool.map(one, range(LIVES)) for r in part]
    lines = [f"Синтетика Казахстана: {LIVES} жизней по {YEARS} г., прогноз от даты каждые {STEP} дней, {PATHS} путей, {len(rows)} прогнозов.", "",
             "| горизонт | факт | прогноз (среднее) | Brier | Brier базовой частоты | навык |", "|---|---|---|---|---|---|"]
    s = summarize(rows)
    for h, v in s.items():
        lines.append(f"| {h} д. | {v['actual']:.1%} | {v['mean_forecast']:.1%} | {v['brier']:.3f} | {v['brier_base_rate']:.3f} | {v['skill']:+.0%} |")
    ahead = [r for r in rows if r["pos"]]
    sa = summarize(ahead)
    lines += ["", f"Только прогнозы от даты, когда деньги ещё есть ({len(ahead)} из {len(rows)}; без очевидных случаев «уже в минусе»):", "",
              "| горизонт | факт | прогноз | Brier | Brier базовой частоты | навык |", "|---|---|---|---|---|---|"]
    for h, v in sa.items():
        lines.append(f"| {h} д. | {v['actual']:.1%} | {v['mean_forecast']:.1%} | {v['brier']:.3f} | {v['brier_base_rate']:.3f} | {v['skill']:+.0%} |")
    lines += [f"- 90 д., корзина {b / 10:.1f}-{(b + 1) / 10:.1f}: n={n}, прогноз {pf:.2f}, факт {ya:.2f}" for b, n, pf, ya in sa[90]["reliability"]]
    lines += ["", "Brier против базовой частоты своего профиля (сильнее общей: знает, кто в какой группе; частоты взяты из той же выборки):", ""]
    for h in kz.CONFIG["horizons_days"]:
        err = []
        for prof in kz.PROFILES:
            sub = [r for r in rows if r["profile"] == prof]
            y = np.array([r[f"y{h}"] for r in sub])
            err += list((y.mean() - y) ** 2)
        lines.append(f"- {h} д.: базовая по профилю {np.mean(err):.3f}, прогноз приложения {s[h]['brier']:.3f}")
    lines += ["", "Надёжность (90 д.): корзина прогноза, число, среднее прогноза, доля разрывов", ""]
    lines += [f"- {b / 10:.1f}-{(b + 1) / 10:.1f}: n={n}, прогноз {pf:.2f}, факт {ya:.2f}" for b, n, pf, ya in s[90]["reliability"]]
    lines += ["", "По профилям (90 д.):", "", "| профиль | прогнозов | факт | прогноз | Brier | базовая |", "|---|---|---|---|---|---|"]
    for prof in kz.PROFILES:
        sub = [r for r in rows if r["profile"] == prof]
        v = summarize(sub)[90]
        lines.append(f"| {prof} | {v['n']} | {v['actual']:.1%} | {v['mean_forecast']:.1%} | {v['brier']:.3f} | {v['brier_base_rate']:.3f} |")
    text = "\n".join(lines)
    print(text, f"\n({time.time() - t0:.0f} с)")
    if "--save" in sys.argv:
        label = sys.argv[sys.argv.index("--save") + 1]
        (ROOT / "evaluation" / "results" / f"{date.today():%Y-%m-%d}-{label}.md").write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
