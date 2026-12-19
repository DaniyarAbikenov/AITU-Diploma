"""Daily limit v2, step 5: the simple limit against the probabilistic one on synthetic lives (research material).

For each origin day t the app's engine is called (engine/montecarlo.simulate, variable_spend=False); only the inputs
are built here, as in research-paper/backtest/shortfall_backtest.py. Then "a person" spends exactly the limit every day
on the REALISED future (real payment dates and amounts, real payout date) until the payout arrives; the money
"did not last" when the balance goes below zero on a day before it. Run:
    DATABASE_URL=sqlite:// python evaluation/limit_experiment.py <out.json> [lives_per_world] [seed0]
Worlds: stipend (student), salary (two payouts), salary_late (the same, payouts arrive 0-7 days late, in history too),
freelance (irregular income, none confirmed), family (large stable salary). Not covered: social benefits and foreign
currency payments (the generator has neither).
"""
import json, sys, time
from dataclasses import replace
from datetime import date, timedelta
from multiprocessing import Pool
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "backend"), str(HERE)]
OUT = Path(sys.argv[1]); LIVES = int(sys.argv[2]) if len(sys.argv) > 2 else 40
SEED0 = int(sys.argv[3]) if len(sys.argv) > 3 else 40_000
import backtest as bt  # noqa: E402
from app.engine import montecarlo as mc  # noqa: E402
from app.engine.income_model import Payout, monthly_payout  # noqa: E402
from app.parsers import synthetic_life as sl  # noqa: E402
from app.services.ledger import Context, Ob, Due  # noqa: E402

PATHS, CAP, FIXED, ALPHA = 2000, 45, 14, 0.10
TOL = 500.0  # tenge: a shortfall below this is rounding, not a shortfall
WORLDS = {"stipend": ("student", False), "salary": ("salary", False), "salary_late": ("salary", True),
          "freelance": ("irregular", False), "family": ("family", False)}
DAYS = {"ТОО «Альфа» — зарплата": 5, "ТОО «Альфа» — аванс": 20, "Стипендия и подработка": 25}
DELAYS = (0, 0, 0, 1, 1, 2, 3, 5, 7)


def plan(life, t):
    last = {x.merchant: -x.amount for x in life.txs if x.on <= t and x.amount < 0}
    out = []
    for s in life.truth.schedules:
        if s.kind in ("rent", "utility", "credit", "installment", "subscription") and not s.yearly and s.start <= t:
            if s.kind in ("installment", "credit") and s.end <= t:
                continue
            out.append(Ob(s.merchant, s.kind, last.get(s.merchant, s.amount), s.day, f"{s.end.year}-{s.end.month:02d}"))
    return out


def calendar(m, day):
    return date(m.year, m.month, min(day, 28))  # the app's calendar date: no weekend shift, so an early payout is a delay of -1 or -2


def delays_of(life, t, name):
    """Days each past payout of the source came after its calendar date, last 12 months, from 3 payouts."""
    out = []
    for x in life.txs:
        if x.category == "income" and x.merchant == name and t - timedelta(days=366) <= x.on <= t:
            c = min((calendar(x.on.replace(day=1) + timedelta(days=k), DAYS[name]) for k in (-31, 0, 31)),
                    key=lambda d: abs((x.on - d).days))
            out.append((x.on - c).days)
    return tuple(out) if len(out) >= 3 else ()


def first_idx(row_bool):
    i = np.flatnonzero(row_bool)
    return int(i[0]) if len(i) else None


def limits(ctx, payouts, seed, kind):
    """(simple, probabilistic, chance, per-path x) in tenge a day."""
    H = FIXED if kind == "freelance" else CAP
    # simple: the confirmed money only; payments by the plan, the horizon to the day before the next calendar payout
    conf = [p for p in payouts if p.prob >= 1.0]
    if conf:
        nxt = []
        for p in conf:
            for k in range(0, 40):
                d = ctx.as_of + timedelta(days=k + 1)
                if d == calendar(d, p.day):
                    nxt.append(k + 1); break
        Hs = max(1, min(nxt) - 1) if nxt else FIXED
    else:
        Hs = FIXED
    flow = mc.simulate(replace(ctx, payouts=[]), CAP, 1, seed, variable_spend=False)[0]  # balance after payments only
    simple = max(0.0, float(np.floor(min(flow[d] / d for d in range(1, Hs + 1)))))
    # probabilistic: payouts with their delays, one run, an arrival day per path from the same draws
    c2 = replace(ctx, payouts=payouts)  # a delay moves the day a payout comes; money counts up to the day before it
    n = PATHS
    money = mc.simulate(c2, CAP, n, seed, variable_spend=False)[:, 1:]  # column k: money at the end of day k + 1
    inc = mc.draw_income(c2, CAP, n, seed)
    arrive = np.where((inc > 0).any(axis=1), (inc > 0).argmax(axis=1), CAP)  # day index of the first income
    ar = np.minimum(arrive, H)  # days before it count
    day = np.arange(1, CAP + 1)
    a = money / day
    a[np.arange(CAP) >= np.maximum(ar, 1)[:, None]] = np.inf
    x = a.min(axis=1)
    x = np.where(np.isfinite(x), x, 0.0) + 1e-6
    prob = max(0.0, float(np.floor(np.quantile(x, ALPHA, method="lower"))))
    return simple, prob, float((x >= simple).mean()), Hs


def lasts(real_pay, B, L, a_real):
    """The money lasts when the balance stays >= 0 on the days before the payout arrives."""
    bal = B - np.cumsum(real_pay[:a_real]) - L * np.arange(1, a_real + 1)
    return float(bal.min())


def one(job):
    i, world = job
    prof_name, late = WORLDS[world]
    rng = np.random.default_rng([SEED0 + i, list(WORLDS).index(world)])
    kind = "freelance" if prof_name == "irregular" else "fixed"
    p = sl.PROFILES[prof_name]
    from dataclasses import replace as rp
    p = rp(p, level=p.level * float(rng.lognormal(0, 0.2)), income_amount=p.income_amount * float(rng.lognormal(0, 0.1)))
    end = date(2024, 1, 1) + timedelta(days=int(rng.integers(100, 1000)))
    life = sl.generate(p, end - timedelta(days=int(365.25 * 3) + 200), end, seed=SEED0 + i)
    if late:  # every payout comes 0-7 days after its calendar date (the history shows it)
        life.txs = [replace(x, on=x.on + timedelta(days=int(rng.choice(DELAYS)))) if x.category == "income" else x for x in life.txs]
    sched = {s.merchant for s in life.truth.schedules}
    inc_days = sorted(x.on for x in life.txs if x.category == "income")
    recs = []
    for k in range(5):
        t = end - timedelta(days=CAP + 1 + 30 * k)
        base = Context(as_of=t, balance=0, obligations=plan(life, t), incomes=[], txs=life.txs, cat_names={}, cat_fx={})
        ctx = bt.plan_dated(bt.at(base, t))
        # yearly payments the user has entered: their dates inside the window are known
        ctx.planned = [Due(s.merchant, d, -next((x.amount for x in life.txs if x.on == d and x.merchant == s.merchant), s.amount))
                       for s in life.truth.schedules if s.yearly for d in s.dates if t < d <= t + timedelta(days=CAP)]
        month = sum(-x.amount for x in ctx.txs if x.amount < 0 and x.on > t - timedelta(days=90)) / 3
        ctx.balance = B = round(float(rng.uniform(0.5, 1.6)) * month, -2)
        past = [x for x in life.txs if x.category == "income" and x.on <= t]
        if kind == "freelance":
            tot = {}
            for x in past:
                tot[(x.on.year, x.on.month)] = tot.get((x.on.year, x.on.month), 0) + x.amount
            v = [tot.get((d.year, d.month), 0.0) for d in [(t.replace(day=1) - timedelta(days=30 * j)) for j in range(1, 7)]]
            payouts = [monthly_payout("irregular", float(np.mean(v)), 15, False, True, max(1.0, min(v)), max(v))]
        else:
            last = {x.merchant: x.amount for x in past}
            payouts = [replace(monthly_payout(m, a, DAYS[m], True, True), source=j, delays=delays_of(life, t, m))
                       for j, (m, a) in enumerate(last.items())]
        seed = i * 100003 + t.toordinal()
        simple, prob, chance, Hs = limits(ctx, payouts, seed, kind)
        _, prob2, _, _ = limits(ctx, payouts, seed + 1, kind)  # another draw of the same futures: the noise of the number
        # realised future
        real_pay = np.zeros(CAP + 1)
        for x in life.txs:
            d = (x.on - t).days
            if 1 <= d <= CAP and x.amount < 0 and x.merchant in sched:
                real_pay[d - 1] -= x.amount
        nxt = [(d - t).days for d in inc_days if d > t]
        a_real = FIXED if kind == "freelance" else min(CAP, (nxt[0] if nxt else CAP + 1) - 1)
        if kind == "freelance":
            a_real = min(FIXED, (nxt[0] - 1) if nxt and nxt[0] - 1 < FIXED else FIXED)
        a_real = max(1, a_real)
        recs.append({"world": world, "i": i, "k": k, "B": B, "simple": simple, "prob": prob, "chance": chance,
                     "min_simple": lasts(real_pay, B, simple, a_real), "min_prob": lasts(real_pay, B, prob, a_real),
                     "window": a_real, "prob2": prob2, "month": month})
    return recs


def summarize(recs):
    out = {}
    for w in [*WORLDS, "all"]:
        r = [x for x in recs if w == "all" or x["world"] == w]
        pos = [x for x in r if x["simple"] > 0 or x["prob"] > 0]
        if not r:
            continue
        mean = lambda a: float(np.mean(a)) if len(a) else None
        ok_s = np.array([x["min_simple"] >= -TOL for x in r], float)
        ok_p = np.array([x["min_prob"] >= -TOL for x in r], float)
        ch = np.array([x["chance"] for x in r])
        brier = float(np.mean((ch - ok_s) ** 2)); base = float(np.mean((ok_s.mean() - ok_s) ** 2))
        both = [x for x in r if x["simple"] > 0 and x["prob2"] > 0]
        jump = [abs(x["prob"] - x["prob2"]) / max(x["prob"], 1) for x in r if x["prob"] > 0]
        out[w] = {"n": len(r), "fail_simple": float(1 - ok_s.mean()), "fail_prob": float(1 - ok_p.mean()),
                  "mean_simple": mean([x["simple"] for x in r]), "mean_prob": mean([x["prob"] for x in r]),
                  "mean_simple_pos": mean([x["simple"] for x in pos]), "mean_prob_pos": mean([x["prob"] for x in pos]),
                  "brier": brier, "brier_const": base, "p_chance": float(ch.mean()),
                  "noise_gt5": float(np.mean(np.array(jump) > 0.05)) if jump else None,
                  "zero_simple": float(np.mean([x["simple"] == 0 for x in r])), "zero_prob": float(np.mean([x["prob"] == 0 for x in r]))}
    return out


if __name__ == "__main__":
    t0 = time.time()
    jobs = [(i, w) for w in WORLDS for i in range(LIVES)]
    with Pool(8) as pool:
        recs = [r for rs in pool.map(one, jobs, chunksize=2) for r in rs]
    res = summarize(recs)
    OUT.write_text(json.dumps({"lives": LIVES, "paths": PATHS, "alpha": ALPHA, "seconds": time.time() - t0,
                               "summary": res, "records": recs}, ensure_ascii=False))
    for w, v in res.items():
        print(w, {k: (round(x, 3) if isinstance(x, float) else x) for k, x in v.items()})
    print("done", len(recs), round(time.time() - t0, 1), "s")
