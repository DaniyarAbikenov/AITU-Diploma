"""What the set-aside rules can do for a heavy payment (research material: a SIMULATION, not a measured effect).

Synthetic lives get one heavy payment 45 to 150 days ahead. On every payout before it the app's own rules
(services/nudges: payouts_until, payout_step) say how much to put aside; a person follows a message with
probability `r`. Two things are reported: whether the sum is there on the day (mechanics of the schedule), and whether
the payment then passes without a negative balance. The second depends on an assumption that cannot be checked on
synthetic data: which part `k` of the money put aside would otherwise have been spent (k = 0: moving money changes
nothing, so the result equals doing nothing).

    DATABASE_URL=sqlite:// python evaluation/nudge_sim.py [lives]
"""
import sys
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend")]
from app.parsers import synthetic_life as sl  # noqa: E402
from app.services import nudges  # noqa: E402

SEED0, HORIZON = 50_000, 160
RATES, KEPT = (0.2, 0.4, 0.6, 1.0), (0.0, 0.5, 1.0)
MAX_SHARE = nudges.VARIABLES["nudge.max_payout_share_pct"][0]
CUSHION = nudges.VARIABLES["payday.cushion_days"][0]


def one(i):
    rng = np.random.default_rng([SEED0 + i])
    name = list(sl.PROFILES)[i % 4]
    prof = sl.PROFILES[name]
    prof = replace(prof, level=prof.level * float(rng.lognormal(0, 0.2)),
                   income_amount=prof.income_amount * float(rng.lognormal(0, 0.1)))
    t = date(2024, 1, 1) + timedelta(days=int(rng.integers(0, 900)))
    life = sl.generate(prof, t - timedelta(days=365), t + timedelta(days=HORIZON), seed=SEED0 + i)
    past = [x for x in life.txs if t - timedelta(days=90) < x.on <= t]
    income_month = sum(x.amount for x in past if x.amount > 0) / 3
    out_day = -sum(x.amount for x in past if x.amount < 0) / 90
    if income_month <= 0:
        return None
    amount = int(round(income_month * float(rng.uniform(0.2, 1.2)), -3) * 100)  # minor units
    due = t + timedelta(days=int(rng.integers(45, 151)))
    balance = float(rng.uniform(0, 1.5)) * out_day * 30

    future = [x for x in life.txs if t < x.on <= due + timedelta(days=7)]
    # a payout is a day that brings a noticeable part of the month's income (a confirmed salary in the app)
    big = lambda x: x.amount >= 0.2 * income_month
    paydays = sorted({x.on for x in future if big(x) and x.on < due})
    if not paydays:
        return None
    net = np.zeros((due - t).days + 8)
    for x in future:
        net[(x.on - t).days] += x.amount
    net[(due - t).days] -= amount / 100
    days = sorted({x.on.day for x in past if big(x)})

    def follow(r, draws):
        left, saved, kept_by_day, steps = amount, 0, np.zeros_like(net), []
        for n, day in enumerate(paydays):
            payout = int(sum(x.amount for x in future if x.on == day and x.amount > 0) * 100)
            until = paydays[n + 1] if n + 1 < len(paydays) else day + timedelta(days=30)
            # as services/payday_plan: the money there is, less the spending until the next payout and a cushion
            money = balance + float(net[: (day - t).days + 1].sum()) - saved / 100
            free = max(0, int((money - out_day * ((until - day).days + CUSHION)) * 100))
            step = nudges.payout_step(left, nudges.payouts_until(day, days, due), free, payout, MAX_SHARE)
            if step.full_minor:
                steps.append(step.status)
            if draws[n] < r and step.minor > 0:
                saved += step.minor
                left -= step.minor
                kept_by_day[(day - t).days] += step.minor / 100
        return saved, kept_by_day, steps

    def passes(extra):
        bal = balance + np.cumsum(net + extra)
        return bool(bal[(due - t).days:].min() >= 0)

    draws = rng.random(len(paydays))
    rec = {"payouts": len(paydays), "base": passes(0), "r": {}}
    for r in RATES:
        saved, by_day, steps = follow(r, draws)
        rec["r"][r] = {"funded": saved >= amount, "share": min(1.0, saved / amount), "steps": steps,
                       "covered": {k: passes(k * by_day) for k in KEPT}}
    return rec


def report(recs, lives) -> str:
    n = len(recs)
    pct = lambda v: f"{100 * np.mean(v):.1f}%"
    steps = [s for r in recs for s in r["r"][1.0]["steps"]]
    out = ["# Взносы на тяжёлый платёж: что дают правила (симуляция)", "",
           f"Это симуляция, а не измеренный эффект. {n} синтетических жизней из {lives}, платёж 0,2–1,2 месячного "
           f"дохода через 45–150 дней, взнос не больше {MAX_SHARE}% выплаты. Скрипт: `evaluation/nudge_sim.py`.", "",
           "## Успевает ли сумма накопиться (механика расписания)", "",
           "| доля выполненных напоминаний | накоплено полностью к сроку | средняя накопленная доля |", "|---|---|---|"]
    for r in RATES:
        out.append(f"| {r:.0%} | {pct([x['r'][r]['funded'] for x in recs])} | {pct([x['r'][r]['share'] for x in recs])} |")
    out += ["", f"Расписание при полном выполнении: взнос целиком {pct([s == 'full' for s in steps])}, частично "
            f"{pct([s == 'partial' for s in steps])}, не из чего {pct([s == 'none' for s in steps])} выплат.", "",
            "## По числу выплат до срока (выполнены все)", "", "| выплат | n | накоплено полностью |", "|---|---|---|"]
    for label, ok in (("1–2", lambda p: p <= 2), ("3–5", lambda p: 3 <= p <= 5), ("6 и больше", lambda p: p >= 6)):
        rows = [x for x in recs if ok(x["payouts"])]
        if rows:
            out.append(f"| {label} | {len(rows)} | {pct([x['r'][1.0]['funded'] for x in rows])} |")
    out += ["", "## Платёж проходит без минуса (зависит от допущения)", "",
            f"Без напоминаний: {pct([x['base'] for x in recs])}. `k` — какая часть отложенного иначе была бы потрачена.", "",
            "| доля выполненных | k = 0 | k = 0,5 | k = 1 |", "|---|---|---|---|"]
    for r in RATES:
        out.append(f"| {r:.0%} | " + " | ".join(pct([x["r"][r]["covered"][k] for x in recs]) for k in KEPT) + " |")
    out += ["", "## Ограничения", "",
            "Доход и траты взяты из генератора и не реагируют на напоминания, кроме доли `k`. Доля выполняющих и `k` "
            "не измерены: для них нужен пилот (скрипт выгрузки `research/assistant/export_events.py`)."]
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    lives = int(sys.argv[1]) if len(sys.argv) > 1 else 800
    recs = [r for r in map(one, range(lives)) if r]
    text = report(recs, lives)
    (ROOT / "evaluation" / "results" / "2026-12-17-nudge-rules-simulation.md").write_text(text)
    print(text)
