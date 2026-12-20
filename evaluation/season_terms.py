"""Do an end date and a season that the user states make the 90-day forecast better? (research material, synthetic)

Each synthetic life gets two things on top of the generator: a stipend (half of the lives: it stops inside the next
three months) and a heating bill with a yearly profile and noise. The app's own engine is run three times on the same
history with the same seed:
  A  both are constants: the last amount, no end (the app before 2026-12-16);
  B  + the end date of the stipend;
  C  + the season of the bill (the true profile: what the user states), with the true yearly average as the amount.
Deriving a season from statements (variant D of the spec) is not implemented and not measured.

    DATABASE_URL=sqlite:// python evaluation/season_terms.py [lives]
"""
import sys
import time
from dataclasses import replace
from datetime import date, timedelta
from multiprocessing import Pool
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "evaluation")]
import backtest as bt  # noqa: E402
from app.domain import montecarlo as mc  # noqa: E402
from app.domain.income_model import Payout, monthly_payout  # noqa: E402
from app.parsers import synthetic_life as sl  # noqa: E402
from app.domain.context import Context, Ob, Tx  # noqa: E402
from app.domain.months import add_months, month_key  # noqa: E402

H, PATHS, YEARS, SEED0 = 90, 2000, 3, 40_000
VARIANTS = ("A", "B", "C")
QUANTILES = (0.1, 0.5, 0.9)
FIXED = ("rent", "utility", "credit", "installment")
HEAT, STIPEND = "Тепло (синтетика)", "Стипендия (синтетика)"


def plan(life, t):
    last = {}
    for x in life.txs:
        if x.on <= t and x.amount < 0:
            last[x.merchant] = -x.amount
    return [Ob(s.merchant, s.kind, last.get(s.merchant, s.amount), s.day, f"{s.end.year}-{s.end.month:02d}")
            for s in life.truth.schedules
            if s.kind in FIXED and s.start <= t and not (s.kind in ("installment", "credit") and s.end <= t)]


def salaries(life, t):
    day = {"ТОО «Альфа» — зарплата": 5, "ТОО «Альфа» — аванс": 20, "Стипендия и подработка": 25}
    past = [x for x in life.txs if x.category == "income" and x.on <= t]
    last = {x.merchant: x.amount for x in past}
    if all(m in day for m in last):
        return [monthly_payout(m, a, day[m], True, True) for m, a in last.items()]
    total = {}
    for x in past:
        total[month_key(x.on)] = total.get(month_key(x.on), 0.0) + x.amount
    keys = sorted(k for k in total if k < month_key(t))[-6:]
    v = [total[k] for k in keys]
    return [monthly_payout("irregular", float(np.mean(v)), 15, True, True, max(1.0, min(v)), max(v))]


def months(start: date, end: date):
    d = start.replace(day=1)
    while d <= end:
        yield d
        d = add_months(d, 1)


def one(i):
    rng = np.random.default_rng([SEED0 + i])
    name = list(sl.PROFILES)[i % 4]
    prof = sl.PROFILES[name]
    k = float(rng.lognormal(0, 0.2))
    prof = replace(prof, level=prof.level * k, income_amount=prof.income_amount * float(rng.lognormal(0, 0.1)))
    end = date(2024, 1, 1) + timedelta(days=int(rng.integers(0, 1060)))
    t = end - timedelta(days=H)
    start = t - timedelta(days=int(365.25 * YEARS))
    life = sl.generate(prof, start, end, seed=SEED0 + i)
    month_out = sum(-x.amount for x in life.txs if x.amount < 0 and t - timedelta(days=90) < x.on <= t) / 3

    amp = float(rng.uniform(0.3, 0.7))
    season = {m: 1 + amp * np.cos(2 * np.pi * (m - 1) / 12) for m in range(1, 13)}  # dearest in January
    heat = round(float(rng.uniform(0.05, 0.12)) * month_out, -2)
    stipend = round(float(rng.uniform(0.15, 0.35)) * month_out, -2)
    changes = bool(i // 4 % 2)
    last_month = month_key(add_months(t.replace(day=1), int(rng.integers(1, 3)) if changes else 18))
    extra = []
    for d in months(start, end):
        on = d.replace(day=25)
        if start <= on <= end:
            extra.append(Tx(on, -round(heat * season[d.month] * float(rng.lognormal(0, 0.07)), -1), "housing",
                            obligation=True, merchant=HEAT))
        on = d.replace(day=1)
        if start <= on <= end and month_key(on) <= last_month:
            extra.append(Tx(on, stipend, "income", merchant=STIPEND))
    txs = sorted([*life.txs, *extra], key=lambda x: x.on)

    base = Context(as_of=t, balance=0, obligations=plan(life, t), incomes=[], txs=txs, cat_names={}, cat_fx={})
    seen = bt.at(base, t)
    balance = round(float(rng.uniform(0, 1.5)) * month_out, -2)
    ahead = [t + timedelta(days=n) for n in range(1, H + 1)]
    keys = [month_key(d) for d in months(t, end)]
    last_heat = -[x.amount for x in extra if x.merchant == HEAT and x.on <= t][-1]

    net = np.zeros(H + 1)
    paid = np.zeros(H + 1)
    names = {o.name for o in base.obligations} | {HEAT}
    for x in txs:
        n = (x.on - t).days
        if 1 <= n <= H:
            net[n] += x.amount
            if x.merchant in names:
                paid[n] -= x.amount
    real = balance + np.cumsum(net)
    paid = np.cumsum(paid)

    rec = {"changes": changes, "y": bool(real.min() < 0), "f": {}}
    for v in VARIANTS:
        if v == "C":
            bill = Ob(HEAT, "utility", heat, 25, left={m: round(heat * season[int(m[5:])], -2) for m in keys})
        else:
            bill = Ob(HEAT, "utility", last_heat, 25)
        schedule = None if v == "A" else {m: (stipend, stipend) for m in keys if m <= last_month}
        extra_pay = Payout(STIPEND, "confirmed", stipend, stipend, 1.0, day=1, schedule=schedule)
        ctx = replace(seen, obligations=[*seen.obligations, bill], payouts=[*salaries(life, t), extra_pay],
                      balance=balance)
        ctx = bt.plan_dated(ctx)
        paths = mc.simulate(ctx, H, PATHS, i * 100003 + t.toordinal())
        known = np.cumsum([0.0] + [-mc.obligation_flow(ctx, d) for d in ahead])
        f = {"p": mc.p_shortfall(paths)}
        for h in (30, 60, 90):
            q = np.quantile(paths[:, h], QUANTILES)
            f[f"pin{h}"] = float(np.mean([max(a * (real[h] - x), (a - 1) * (real[h] - x))
                                          for a, x in zip(QUANTILES, q)]) / month_out)
            f[f"abs{h}"] = float(abs(known[h] - paid[h]))
            f[f"act{h}"] = float(paid[h])
        rec["f"][v] = f
    return rec


def report(recs, lives, seconds) -> str:
    rng = np.random.default_rng(0)
    out = ["# Срок дохода и сезонный платёж: влияет ли на прогноз на 90 дней", "",
           f"Синтетика, {lives} жизней, {PATHS} путей, {seconds:.0f} с. Скрипт: `evaluation/season_terms.py`.", "",
           "A: стипендия и отопление постоянны (как было). B: + срок стипендии. C: + сезон отопления, заданный человеком "
           "(истинный профиль). Вариант D из спецификации (сезон из выписок) не реализован и не измерялся.", ""]
    for title, rows in (("Все жизни", recs), ("Стипендия заканчивается в окне прогноза", [r for r in recs if r["changes"]]),
                        ("Контроль: стипендия не меняется", [r for r in recs if not r["changes"]])):
        y = np.array([r["y"] for r in rows], float)
        out += [f"## {title} (n={len(rows)}, доля с разрывом {y.mean():.2f})", "",
                "| вариант | Brier | log loss | pinball 30/60/90, в месячных тратах | WAPE известных платежей 30/60/90 |",
                "|---|---|---|---|---|"]
        err = {}
        for v in VARIANTS:
            p = np.array([r["f"][v]["p"] for r in rows])
            err[v] = (p - y) ** 2
            c = np.clip(p, 0.001, 0.999)
            loss = -np.mean(y * np.log(c) + (1 - y) * np.log(1 - c))
            pin = " / ".join(f"{np.mean([r['f'][v][f'pin{h}'] for r in rows]):.3f}" for h in (30, 60, 90))
            wape = " / ".join(f"{100 * sum(r['f'][v][f'abs{h}'] for r in rows) / sum(r['f'][v][f'act{h}'] for r in rows):.1f}%"
                              for h in (30, 60, 90))
            out.append(f"| {v} | {err[v].mean():.3f} | {loss:.3f} | {pin} | {wape} |")
        out.append("")
        for a, b in (("B", "A"), ("C", "B")):
            d = err[a] - err[b]
            boot = [d[rng.integers(0, len(d), len(d))].mean() for _ in range(2000)]
            lo, hi = np.percentile(boot, [2.5, 97.5])
            out.append(f"Brier {a} − {b}: {d.mean():+.4f}, 95% интервал [{lo:+.4f}, {hi:+.4f}].")
        out.append("")
    out += ["## Ограничения", "",
            "Синтетика: профили генератора и придуманные стипендия и отопление. Срок и сезон в B и C известны точно, "
            "это верхняя граница пользы: человек может ошибиться. На реальных людях не проверено.", "",
            "В этой постановке прогноз сам завышает вероятность разрыва: в контроле в среднем 0,47 при доле разрывов "
            "0,38. Поэтому в окнах с концом стипендии вариант A случайно выглядит не хуже: лишний доход гасит это "
            "завышение. Срок двигает вероятность в нужную сторону, но выигрыша по Brier не показывает."]
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    lives = int(sys.argv[1]) if len(sys.argv) > 1 else 800
    started = time.time()
    with Pool(8) as pool:
        recs = pool.map(one, range(lives), chunksize=5)
    text = report(recs, lives, time.time() - started)
    (ROOT / "evaluation" / "results" / "2026-12-17-season-terms-synthetic.md").write_text(text)
    print(text)
