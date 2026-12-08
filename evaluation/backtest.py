"""Rolling-origin backtest of the balance forecast (the app's own Monte Carlo engine).

For each origin date t the engine sees only operations up to t and simulates the next 90 days without income; the
result is compared with what really left the accounts. Income is taken as known, so the error of the balance change
is the error of the spending side. The obligations are today's list applied to the past (the app keeps no history of it).

Run from backend/ (only aggregate numbers are printed):
    python ../evaluation/backtest.py --email you@example.com          # DATABASE_URL points at a COPY of the data
    python ../evaluation/backtest.py --synthetic 10                   # generated Kaspi + Halyk histories
"""
import argparse
import sys
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.engine import montecarlo as mc  # noqa: E402
from app.parsers import synthetic  # noqa: E402
from app.services.ledger import FIXED_CATEGORIES, Context, Ob, Tx, _fill_variable_spend, uncovered_fixed  # noqa: E402

HORIZONS = (30, 60, 90)
MIN_HISTORY = 90


def everyday(t: Tx) -> bool:
    return t.amount < 0 and t.category not in FIXED_CATEGORIES and t.category != "savings" and not t.obligation


def at(base: Context, origin: date, stated: float | None, uncovered: bool) -> Context:
    ctx = replace(base, as_of=origin, txs=[t for t in base.txs if t.on <= origin], balance=0.0, fx_cash=0.0,
                  payouts=[], planned=[], planned_daily=stated, var_by_weekday={}, uncovered_fixed=0.0)
    _fill_variable_spend(ctx)
    if uncovered:
        ctx.uncovered_fixed = uncovered_fixed(ctx)
    return ctx


def run(base: Context, stated: float | None, uncovered: bool, step: int, paths: int) -> dict:
    first, end = min(t.on for t in base.txs), max(t.on for t in base.txs)
    rows: dict[str, list] = {}

    def add(key, value):
        rows.setdefault(key, []).append(value)

    origin = first + timedelta(days=MIN_HISTORY)
    while origin + timedelta(days=HORIZONS[0]) <= end:
        ctx = at(base, origin, stated, uncovered)
        seed = origin.toordinal()
        out = -mc.simulate(ctx, HORIZONS[-1], paths, seed)  # money gone by day i
        draws = mc.draw_spend(ctx, HORIZONS[0], paths, seed).mean(axis=0)  # expected everyday spending of each day
        spent = np.array([sum(-t.amount for t in base.txs if everyday(t) and t.on == origin + timedelta(days=i))
                          for i in range(1, HORIZONS[0] + 1)])
        add("day_abs", float(np.abs(spent - draws).mean()))
        add("avg_abs", abs(spent.mean() - draws.mean()))
        add("avg_ape", abs(spent.mean() - draws.mean()) / spent.mean() if spent.mean() else np.nan)
        add("avg_bias", draws.mean() - spent.mean())
        for h in HORIZONS:
            if origin + timedelta(days=h) > end:
                continue
            real = sum(-t.amount for t in base.txs
                       if t.amount < 0 and t.category != "savings" and origin < t.on <= origin + timedelta(days=h))
            lo, med, hi = np.percentile(out[:, h], [10, 50, 90])
            add(f"abs{h}", abs(med - real))
            add(f"ape{h}", abs(med - real) / real if real else np.nan)
            add(f"bias{h}", real - med)  # > 0: the forecast balance was too optimistic
            add(f"cov{h}", lo <= real <= hi)
        origin += timedelta(days=step)
    return rows


def real_context(email: str) -> tuple[Context, float | None]:
    from sqlalchemy import select

    from app.core.config import as_of
    from app.core.db import SessionLocal
    from app.models import Obligation, User
    from app.services.ledger import build_context

    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        if user is None:
            sys.exit("user not found")
        ctx = build_context(db, user, as_of(user))
        # today's obligations, as if they had always been there
        ctx.obligations = [Ob(o.name, o.kind, o.amount_minor / 100, o.day_of_month, o.ends_at) for o in db.scalars(
            select(Obligation).where(Obligation.user_id == user.id, Obligation.rejected.is_(False)))]
    return ctx, ctx.planned_daily


def synthetic_context(seed: int) -> Context:
    """Two generated statements. Rent, utilities and the instalment are entered in the plan; the cash loan is not."""
    from app.engine.categorization import categorize

    end = date(2026, 12, 1)
    txs = []
    for bank in ("kaspi", "halyk"):
        for r in synthetic.generate(bank, end - timedelta(days=400), end, seed=seed * 101 + len(bank)).rows:
            if r.merchant.startswith("Перевод"):  # a move between the two own accounts
                continue
            txs.append(Tx(r.booked_on, r.amount_minor / 100, categorize(r.merchant).category_id))
    obligations = [Ob("Аренда", "rent", 220_000, 1), Ob("ЖКУ", "utility", 28_400, 12), Ob("Рассрочка", "installment", 54_300, 10)]
    return Context(as_of=end, balance=0, obligations=obligations, incomes=[], txs=txs, cat_names={}, cat_fx={})


def report(title: str, runs: list[dict]) -> None:
    def mean(key):
        values = [v for r in runs for v in r.get(key, [])]
        return float(np.nanmean(values)) if values else float("nan")

    print(f"\n== {title}  (origins: {sum(len(r['day_abs']) for r in runs)})")
    print(f"everyday spending, next 30 d: per-day MAE {mean('day_abs'):,.0f}; daily average MAE {mean('avg_abs'):,.0f} "
          f"(MAPE {mean('avg_ape') * 100:.0f}%, bias {mean('avg_bias'):+,.0f})")
    for h in HORIZONS:
        print(f"balance after {h} d: MAE {mean(f'abs{h}'):,.0f}  MAPE of outflow {mean(f'ape{h}') * 100:.0f}%  "
              f"balance too optimistic by {mean(f'bias{h}'):+,.0f}  inside 80% band {mean(f'cov{h}') * 100:.0f}%")


def main() -> None:
    ap = argparse.ArgumentParser()
    who = ap.add_mutually_exclusive_group(required=True)
    who.add_argument("--email")
    who.add_argument("--synthetic", type=int, metavar="N")
    ap.add_argument("--step", type=int, default=7)
    ap.add_argument("--paths", type=int, default=2000)
    a = ap.parse_args()
    if a.email:
        ctx, stated = real_context(a.email)
        users, variants = [ctx], [("history", None)] + ([(f"stated {stated:,.0f}/day", stated)] if stated else [])
    else:
        users, variants = [synthetic_context(i + 1) for i in range(a.synthetic)], [("history", None)]
    for name, stated in variants:
        for uncovered in (False, True):
            label = f"{name}, {'with' if uncovered else 'without'} payments outside the plan"
            report(label, [run(u, stated, uncovered, a.step, a.paths) for u in users])
    print("\nnote: windows overlap (step < horizon), so the numbers are indicative")


if __name__ == "__main__":
    main()
