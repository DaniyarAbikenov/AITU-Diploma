"""«План на зарплату» (research/proactive-savings, 0a): what came in → the payments and everyday needs until the next
payout → the cushion → the heavy payments' share of this payout → the goals' share of what is free → what is left to
live on. The limit's own run (`Snapshot.sts`) gives the payments and needs, so the two never disagree. Nothing moves
without a press."""
from datetime import date, timedelta

from sqlalchemy import select

from app.core.money import to_major
from app.domain.safe_to_spend import monthly_date
from app.insights.snapshot import Snapshot
from app.models import GoalContribution
from app.services import analytics, fx, income_links, nudges, salary_split, sinking
from app.services import goals as goal_svc
from app.services import money_plan as mp
from app.services import plan_money as pm
from app.services.accounts import is_liquid

PAYOUT_AGE = 14  # days: a payout older than this gets no plan any more


def received_payouts(s: Snapshot, days: int = PAYOUT_AGE) -> list[tuple]:
    """Confirmed payouts that have arrived: (source, payout date, tenge, operation ids). The twin of `money_plan.awaited_payouts`:
    the same rule of what operation answers a payout."""
    due = []
    for i in s.incomes:
        if not i.confirmed:
            continue
        d = monthly_date(s.as_of.year, s.as_of.month, i.day_of_month)
        if d > s.as_of + timedelta(days=mp.AWAITED_DAYS):
            before = s.as_of.replace(day=1) - timedelta(days=1)
            d = monthly_date(before.year, before.month, i.day_of_month)
        if (s.as_of - d).days <= days and i.pays_in(f"{d.year}-{d.month:02d}"):
            due.append((i, d))
    picked = income_links.by_payout(s.db, s.user)
    used, out = {t.id for ts in picked.values() for t in ts}, []
    for i, d in sorted(due, key=lambda x: (x[1], x[0].id)):
        got = picked.get((i.id, d))
        if got:
            out.append((i, d, sum(s.tenge(t) or 0 for t in got), [t.id for t in got]))
            continue
        low = pm.inc_low(s.db, i, f"{d.year}-{d.month:02d}")
        t = next((t for t in s.cashflow_any(d - timedelta(days=mp.AWAITED_DAYS), s.as_of)
                  if t.id not in used and analytics.is_received_income(t.user_kind, t.category_id, s.tenge(t) or 0)
                  and (t.merchant.strip().lower() == i.name.strip().lower() or 2 * (s.tenge(t) or 0) >= low)), None)
        if t is not None:
            used.add(t.id)
            out.append((i, d, s.tenge(t) or 0, [t.id]))
    return out


def monthly_income(s: Snapshot) -> int | None:
    """The cautious monthly income, else the median of the last three full months."""
    if s.income_floor_minor:
        return s.income_floor_minor
    end = s.as_of.replace(day=1) - timedelta(days=1)
    sums = []
    for _ in range(3):
        sums.append(s.income_minor(end.replace(day=1), end))
        end = end.replace(day=1) - timedelta(days=1)
    known = sorted(v for v in sums if v > 0)
    return known[len(known) // 2] if known else None


def heavy_payments(s: Snapshot, after: date) -> list[dict]:
    """One-off and yearly expenses due after `after` and within the horizon that are big enough to prepare for."""
    pct, absolute = nudges.var(s.db, "nudge.heavy_pct"), nudges.var(s.db, "nudge.heavy_abs_minor")
    horizon = s.as_of + timedelta(days=int(nudges.var(s.db, "nudge.horizon_days")))
    income = monthly_income(s)
    out = []
    set_aside = {e.planned_id: e.amount_minor for e in s.earmarks}  # money the person put aside for it (services/earmark)
    for p in sorted(s.planned, key=lambda p: (p.due_on, p.id)):
        if p.direction != "expense" or p.cancelled or p.fund_on is False or not after < p.due_on <= horizon:
            continue
        g = sinking.fund_of(s.db, p)
        total = fx.kzt(s.db, s.planned_amount_minor(p), p.currency)
        owed = fx.kzt(s.db, s.planned_left_minor(p), p.currency)
        saved = (goal_svc.current_minor(s.db, g, s.as_of) if g else 0) + set_aside.get(p.id, 0)
        left = max(0, owed - saved)
        if owed <= 0 or not nudges.is_heavy(owed, income, pct, absolute):
            continue
        out.append({"payment": p, "goal": g, "name": p.name, "due": p.due_on, "total": total, "owed": owed,
                    "saved": saved, "left": left})
    return out


def history(s: Snapshot, days: list[int], count: int) -> list[nudges.Period]:
    """The last `count` finished periods between payouts, from the operations."""
    if not days:
        return []
    edges, x = [], s.as_of
    while len(edges) <= count and x > s.as_of - timedelta(days=400):
        if x.day in {monthly_date(x.year, x.month, d).day for d in days}:
            edges.append(x)
        x -= timedelta(days=1)
    edges.reverse()
    accounts = {a.id for a in s.usable_accounts if is_liquid(a, s.goal_account_ids)}
    covered = mp.covered_days(s, edges[0], s.as_of) if edges else set()
    paid = {p.transaction.id for p in s.paid_links}
    contributions = list(s.db.scalars(select(GoalContribution).where(GoalContribution.user_id == s.user.id)))
    out = []
    for start, stop in zip(edges, edges[1:], strict=False):
        end = stop - timedelta(days=1)
        ops = [t for t in s.transactions if start <= s.day(t) <= end and not t.voided]
        income = s.income_minor(start, end)
        fixed = sum(-v for t in ops if t.id in paid and (v := s.tenge(t) or 0) < 0)
        needs = round(sum((s.need_on(start + timedelta(days=n)) for n in range((end - start).days + 1)), 0))
        saved = sum(c.amount_minor for c in contributions if start <= c.on <= end)
        linked = {c.transaction_id for c in contributions}
        saved += sum(-v for t in ops if t.savings_topup and t.id not in linked and (v := s.tenge(t) or 0) < 0)
        # balances of the current accounts, walked back from today's
        level = s.liquid_minor or 0
        level -= sum(s.tenge(t) or 0 for t in s.transactions
                     if t.account_id in accounts and end < s.day(t) <= s.as_of and not t.voided)
        closing = low = level
        for d in sorted({s.day(t) for t in ops if t.account_id in accounts}, reverse=True):
            low = min(low, level)
            level -= sum(s.tenge(t) or 0 for t in ops if t.account_id in accounts and s.day(t) == d)
        length = (end - start).days + 1
        every = [v for _, v, _ in mp.everyday_ops(s, start, end) if v]
        out.append(nudges.Period(
            income - fixed - needs, saved, min(low, closing), closing, needs // length,
            covered=sum(1 for d in covered if start <= d <= end) * 10 >= length * 7,
            big_oneoff=bool(every) and income > 0 and max(every) * 4 > income))
    return out


def _stages(st, available: int) -> list[dict]:
    """The money of the plan by stretches: each ends on the day before a planned income can be spent, the last one on
    the last day of the horizon. `money` is what is there by its end after the payments, `needs` the needs up to it."""
    out, left, needs = [], available, 0
    for k in range(st.days):
        if k and st.incoming[k] > 0:
            out.append({"days": k, "until": st.until - timedelta(days=st.days - k), "money": left, "needs": needs})
        left += st.incoming[k] - st.pay_due[k]
        needs += st.due[k] - st.pay_due[k]
    return [*out, {"days": st.days, "until": st.until, "money": left, "needs": needs}]


def pace(stages: list[dict], saved: int, cushion: int) -> dict:
    """What a day can cost once `saved` is put aside. Money that is still to come is not spent before its day: when an
    earlier stretch is the tight one, it gets its own sum a day and the days after it theirs (`later`)."""
    left = [(x["days"], x["money"] - saved, x["until"]) for x in stages]
    days, last, until = left[-1]
    left[-1] = (days, last - min(cushion, max(0, last)), until)
    i = min(range(len(left)), key=lambda n: (max(0, left[n][1]) / left[n][0], -n))
    d, money, end = left[i]
    money = max(0, money)
    if i == len(left) - 1:
        return {"perDayMinor": money // d, "perDayUntil": None, "laterMinor": None}
    later = min(max(0, m - money) // (n - d) for n, m, _ in left[i + 1:])
    return {"perDayMinor": money // d, "perDayUntil": end, "laterMinor": later}


def build(s: Snapshot, editing: bool = False) -> dict:
    """The plan of the latest received payout. `status`: ready | no_payout | no_needs | no_limit | gap.
    `editing`: as it was before the split of this payout, so the window can change it (services/salary_split)."""
    got = received_payouts(s)
    if not got:
        return {"status": "no_payout"}
    day = max(d for _, d, *_ in got)
    received = sum(v for _, d, v, _ in got if d == day)
    usual = sum(pm.inc_low(s.db, i, f"{d.year}-{d.month:02d}") for i, d, *_ in got if d == day)
    if usual and received * 100 < usual * nudges.var(s.db, "payday.min_share_pct"):
        return {"status": "no_payout"}
    base = {"payout": {"date": day, "amount": received, "transactions": [x for _, d, _, ids in got if d == day for x in ids]}}
    st = s.sts
    if st is None or st.horizon != "income":
        return {"status": "no_limit", **base}
    if not s.essential.everyday_known:
        return {"status": "no_needs", **base}
    need_day = st.needs_minor // max(1, st.days)
    cushion = need_day * int(nudges.var(s.db, "payday.cushion_days"))
    mandatory = st.committed_minor
    found = heavy_payments(s, st.until)
    # what this month's sinking funds of these payments hold back is placed by the plan itself
    mine = {h["goal"].id for h in found if h["goal"]}
    back = sum(f.still_this_month_minor for f in s.sinking_funds if f.goal_id in mine and f.due > st.until)
    available = s.liquid_minor - s.protected_minor + back  # money set aside on a spendable account is protected
    split = salary_split.of(s, day) if editing else None
    available += salary_split.counted(s, split)
    # planned one-off incomes that are sure to come before the payout the plan runs to, as the limit counts them (from
    # the day after); one that has come is not there any more and is already in the money on the accounts
    coming = sum(st.incoming)
    stages = _stages(st, available)
    spare = available + coming - mandatory - st.needs_minor
    free = max(0, spare - cushion)
    # only money that has already come can be put aside: the stretches before the next income must keep their needs
    can = min([free, *(max(0, x["money"] - x["needs"]) for x in stages[:-1])])
    days = s.pay_days
    heavy, left_free = [], can
    for h in found:
        already = goal_svc.step_since(s.db, h["goal"], day, s.as_of) if h["goal"] else 0
        k = nudges.payouts_until(s.as_of, days, h["due"], s.settled_payouts)
        step = nudges.payout_step(h["left"], k, left_free, received,
                                  nudges.var(s.db, "nudge.max_payout_share_pct"), already)
        left_free -= step.minor
        heavy.append({**h, "payouts": k, "step": step})

    def v(key: str) -> int:
        return int(nudges.var(s.db, key))

    share = nudges.suggest_share(
        history(s, days, v("payday.history_periods")), v("payday.cushion_days"), v("payday.min_periods"),
        v("payday.idle_days"), v("payday.stretch_pp"), v("payday.step_pp"), v("payday.default_share_pct"),
        v("payday.floor_share_pct"), v("payday.max_share_pct"))
    reserve_need = next((t["needMinor"] for t in mp.targets(s) if t["type"] == "reserve"), 0)
    taken = can - left_free  # by the heavy payments

    def variant(pct: int) -> dict:
        pct = max(v("payday.floor_share_pct"), min(v("payday.max_share_pct"), pct))
        pool = max(0, min(free * pct // 100 - taken, left_free)) // goal_svc.ROUND_MINOR * goal_svc.ROUND_MINOR
        # the sinking funds take their contributions by themselves
        funds = {str(f.goal_id) for f in s.sinking_funds} | {str(i) for i in mine}
        goals = mp.distribute(pool, [t for t in mp.targets(s) if t["type"] == "goal" and t["id"] not in funds])
        placed = sum(x["amountMinor"] for x in goals)
        reserve = min(reserve_need, pool - placed)  # what the goals do not take goes to the reserve while it is short
        saved = taken + placed + reserve
        living = available + coming - mandatory - saved
        return {"sharePct": pct, "goals": goals, "reserveMinor": reserve, "savedMinor": saved, "livingMinor": living,
                **pace(stages, saved, cushion)}

    step_pp = v("payday.step_pp")
    variants = {"careful": variant(share.pct - step_pp), "usual": variant(share.pct),
                "active": variant(share.pct + step_pp)}
    rows = salary_split.rows(s, received, variants["usual"], heavy, split)
    offered = min(can, sum(x["amountMinor"] for x in rows))  # what the window opens with: the notices name the same sum
    return {"status": "gap" if spare < 0 else "ready", **base, "available": available, "coming": coming, "stages": stages,
            "mandatory": mandatory,
            "needs": st.needs_minor, "cushion": cushion, "free": free, "until": st.until, "days": st.days,
            "heavy": heavy, "share": share, "variants": variants, "can": can, "rows": rows,
            "offered": {"savedMinor": offered, **pace(stages, offered, cushion)}, "shortfall": max(0, -spare)}


def out(plan: dict) -> dict:
    """The plan as the API gives it, in tenge."""
    if "payout" not in plan:
        return {"status": plan["status"]}
    res = {"status": plan["status"],
           "payout": {"date": plan["payout"]["date"].isoformat(), "amount": to_major(plan["payout"]["amount"]),
                      "transactionIds": [str(i) for i in plan["payout"]["transactions"]]}}
    if "free" not in plan:
        return res
    money = ("available", "coming", "mandatory", "needs", "cushion", "free", "shortfall")
    res.update({k: to_major(plan[k]) for k in money})
    res["canSave"] = to_major(plan["can"])
    res["rows"] = [{"key": x["key"], "type": x["type"], "id": x["id"], "name": x["name"], "mode": x["mode"],
                    "value": x["value"] / 100, "amount": to_major(x["amountMinor"]),
                    "saved": to_major(x["savedMinor"]) if "savedMinor" in x else None,
                    "total": to_major(x["totalMinor"]) if "totalMinor" in x else None,
                    "due": x["due"].isoformat() if "due" in x else None, "payouts": x.get("payouts")} for x in plan["rows"]]
    res.update(until=plan["until"].isoformat(), days=plan["days"],
               stages=[{"days": x["days"], "until": x["until"].isoformat(), "money": to_major(x["money"]),
                        "needs": to_major(x["needs"])} for x in plan["stages"]],
               share={"pct": plan["share"].pct, "reason": plan["share"].reason, "periods": plan["share"].periods},
               heavy=[{"plannedId": str(h["payment"].id), "name": h["name"], "due": h["due"].isoformat(),
                       "total": to_major(h["total"]), "saved": to_major(h["saved"]), "left": to_major(h["left"]),
                       "payouts": h["payouts"], "amount": to_major(h["step"].minor),
                       "asked": to_major(h["step"].full_minor), "status": h["step"].status} for h in plan["heavy"]],
               variants={name: {"sharePct": x["sharePct"], "saved": to_major(x["savedMinor"]),
                                "living": to_major(x["livingMinor"]), "perDay": to_major(x["perDayMinor"]),
                                "perDayUntil": x["perDayUntil"] and x["perDayUntil"].isoformat(),
                                "perDayLater": None if x["laterMinor"] is None else to_major(x["laterMinor"]),
                                "reserve": to_major(x["reserveMinor"]),
                                "goals": [{"goalId": str(g["id"]), "name": g["name"],
                                           "amount": to_major(g["amountMinor"])} for g in x["goals"]]}
                         for name, x in plan["variants"].items()})
    return res
