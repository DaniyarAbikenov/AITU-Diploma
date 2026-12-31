"""What the rule «a salary due on a day off comes before it» (domain/workdays) gives near such a payday.

kz_gap_backtest.py averages over all dates, and most have no weekend payday near. Here every origin is chosen next to
one: k days before the calendar date of a salary that falls on a weekend. The same engine, the same draws, two payday
rules; the error is |median forecast − actual money| as a share of that salary, over the days from the origin to two days
after the calendar date. The lives of the generator pay before the weekend; «after» are the same lives with employers who
break the rule and pay on Monday: the price of being wrong. Everyday spending is left as the engine draws it.

    cd backend && DATABASE_URL=sqlite:// python ../evaluation/payday_shift.py [lives] [paths] [--save LABEL]
"""
import sys
from collections import defaultdict
from dataclasses import replace
from datetime import date, timedelta
from multiprocessing import Pool

import kz_gap_backtest as gap
import numpy as np
from app.domain import montecarlo as mc
from app.domain.context import Context
from app.domain.months import add_months
from app.domain.safe_to_spend import monthly_date
from app.parsers import synthetic_kz as kz

BEFORE = (4, 3, 2, 1, 0)  # the origin, days before the calendar date
TAIL = 2


def salary_origins(start, end, day):
    """Weekend paydays of the last two years: the first year is the history of the forecast."""
    m = add_months(start.replace(day=1), 12)
    while (d := monthly_date(m.year, m.month, day)) <= end - timedelta(days=TAIL):
        if d.weekday() >= 5:
            yield d
        m = add_months(m, 1)


def one(args):
    i, late = args
    profile, region = ("employee", "family")[i % 2], gap.REGIONS[i // 2 % len(gap.REGIONS)]
    end = date(2026, 11, 30)
    start = end - timedelta(days=int(365.25 * gap.YEARS))
    k = kz.generate_kz(profile, region, start, end, gap.SEED0 + i)
    life = replace(k.life, txs=gap.late_pay(k.txs)) if late else k.life
    net = np.zeros((end - start).days + 1)
    for t in life.txs:
        net[(t.on - start).days] += t.amount
    total = k.opening + np.cumsum(net)
    macro, out = gap.bt.synthetic_macro(), []
    for name, day in list(gap.DAYS.items())[:2]:
        for due in salary_origins(start, end, day):
            for before in BEFORE:
                t = due - timedelta(days=before)
                n, h = (t - start).days, before + TAIL
                pays = [p for p in gap.incomes(life, t) if p.monthly]
                mine = next((p for p in pays if p.name == name), None)
                if mine is None:  # the job is lost
                    continue
                base = Context(as_of=t, balance=0, obligations=gap.plan(life, t), incomes=[], txs=life.txs, cat_names={},
                               cat_fx={}, macro=macro)
                ctx = replace(gap.bt.plan_dated(gap.bt.at(base, t)), balance=float(total[n]))
                actual = total[n + 1:n + h + 1]
                for rule in (False, True):
                    c = replace(ctx, payouts=[replace(p, before_day_off=rule and p.name.startswith("ТОО")) for p in pays])
                    p50 = np.median(mc.simulate(c, h, gap.PATHS, i * 100003 + t.toordinal())[:, 1:], axis=0)
                    out.append((late, before, rule, float(np.abs(p50 - actual).mean() / mine.hi)))
    return out


def main():
    err = defaultdict(list)
    with Pool() as pool:
        for rows in pool.map(one, [(i, late) for late in (False, True) for i in range(gap.LIVES)]):
            for late, before, rule, e in rows:
                err[late, before, rule].append(e)
    lines = [f"Зарплата, чья дата выпала на выходной: {gap.LIVES} жизней (работник, семья), {gap.PATHS} путей.",
             "Средняя ошибка медианы остатка от даты прогноза до 2 дней после даты выплаты, доля этой выплаты.", ""]
    for late in (False, True):
        lines += [f"Работодатель платит {'после выходных (нарушает ст. 113 ТК)' if late else 'до выходных (ст. 113 ТК)'}:", "",
                  "| дней до даты выплаты | случаев | календарная дата | накануне выходного |", "|---|---|---|---|"]
        lines += [f"| {b} | {len(err[late, b, True])} | {np.mean(err[late, b, False]):.0%} | {np.mean(err[late, b, True]):.0%} |"
                  for b in BEFORE]
        lines.append("")
    text = "\n".join(lines).rstrip()
    print(text)
    if "--save" in sys.argv:
        label = sys.argv[sys.argv.index("--save") + 1]
        (gap.ROOT / "evaluation" / "results" / f"{date.today():%Y-%m-%d}-{label}.md").write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
