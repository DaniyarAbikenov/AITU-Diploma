"""Loads a user's data into a plain, DB-free Context that the forecasting engines work on."""
from datetime import date, timedelta

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import as_of as app_today
from app.domain.context import (
    MIN_SPEND_DAYS,
    WINDOW_DAYS,
    Context,
    Due,
    Inc,
    Ob,
    Tx,
    _fill_variable_spend,
    uncovered_fixed,
)
from app.domain.months import add_months, month_key
from app.models import MacroSeries, Obligation, PlannedSettlement, Transaction, User
from app.services import categories, fx
from app.services.accounts import eff_amount, eff_date, is_cashflow

# payments outside the plan leave on the day the history shows instead of evenly (backtest: evaluation/results, task 6)
DATED_EXTRAS = True


def build_context(db: Session, user: User, as_of: date, history_days: int = 400) -> Context:
    from app.insights.snapshot import Snapshot
    from app.services import matching

    snap = Snapshot(db, user, as_of)
    linked = {p.transaction.id for p in matching.paid_links(db, user)}
    linked |= set(db.scalars(select(PlannedSettlement.transaction_id).where(PlannedSettlement.user_id == user.id)))
    month = month_key(as_of)
    ahead = [month_key(add_months(as_of.replace(day=1), k)) for k in range(-1, 24)]  # -1: a payment with a window

    def ob(o: Obligation) -> Ob:
        # the owner of a payment's months is the Snapshot (SoT-011): a rule or an override of the month, else the
        # entered amount in tenge; less what linked operations paid; 0 when marked paid. The same as the daily limit.
        amount = snap.obligation_month_minor(o, month) / 100 if o.active_in(month) else 0.0
        left = {m: v for m in ahead if (v := snap.obligation_due_minor(o, m) / 100) != amount}
        return Ob(o.name, o.kind, amount, o.day_of_month, o.ends_at, left, o.currency or "KZT", bool(o.confirmed), o.id,
                  o.pay_until)

    obligations = [ob(o) for o in snap.obligations]  # confirmed and found ones; rejected are out
    from app.services import expected_income

    payouts = expected_income.load(db, user, as_of, WINDOW_DAYS)
    incomes = [Inc(p.name, p.mid, p.day) for p in payouts if p.monthly]
    horizon_start = as_of - timedelta(days=history_days)
    rows = db.execute(
        select(eff_date, eff_amount, Transaction.category_id, Transaction.id, Transaction.currency, Transaction.merchant,
               Transaction.user_kind, Transaction.savings_topup).where(
            Transaction.user_id == user.id, is_cashflow(), eff_date >= horizon_start, eff_date <= as_of)
    ).all()
    # an operation in a currency without any rate is not known in tenge: left out and counted, never read as 0 ₸
    txs, unpriced = [], 0
    from app.services import analytics

    extras = analytics.debt_extra(db, user)
    for on, amount, cat, tx_id, currency, merchant, kind, topup in rows:
        v = fx.event_kzt(db, amount, currency, on)
        if v is None:
            unpriced += 1
        else:
            txs.append(Tx(on, v / 100, cat, tx_id in linked, currency, merchant or "", kind, bool(topup),
                          extras.get(tx_id, 0) / 100))
    cats = categories.rows(db, user.id)
    cpi = db.scalar(select(MacroSeries).where(MacroSeries.code == "cpi").order_by(MacroSeries.as_of.desc()))
    balance, fx_cash = snap.gap_pool_minor
    ctx = Context(
        as_of=as_of, balance=balance / 100, fx_cash=fx_cash / 100, obligations=obligations, incomes=incomes,
        txs=txs, cat_names=categories.names(db, user.id), cat_fx={c.id: c.fx_sensitivity for c in cats},
        cpi_now=cpi.value if cpi else 9.0, payouts=payouts, unpriced=unpriced,
    )
    from app.services import macro_feed

    macro, ctx.macro_used = macro_feed.prepare(db, as_of)
    if (u_pay := bool(getattr(user, "index_payments", False))) or getattr(user, "index_income", False):
        rate = ctx.macro_used.cpi if ctx.macro_used and ctx.macro_used.cpi_used else None  # fresh official figure only
        if rate is not None:
            ctx.index_payments, ctx.index_income = (rate if u_pay else 0.0), (rate if user.index_income else 0.0)
            ctx.macro_used.index_rate = rate
    if macro is not None:  # switched on and fresh: inflation and the dollar move the level of everyday spending
        ctx.macro, ctx.spend_model = macro, "ext_both"
    _fill_variable_spend(ctx)
    ctx.uncovered_fixed = uncovered_fixed(ctx)
    if DATED_EXTRAS:
        from app.domain import recurring

        ctx.recurring = recurring.outside_plan(ctx.txs, as_of, ctx.obligations, ctx.uncovered_fixed)
    ctx.planned = _planned_dues(snap)
    if snap.needs:
        stated = float(sum(snap.need_on(as_of + timedelta(days=i)) for i in range(1, 31)) / 30) / 100
        if stated > 0 or np.count_nonzero(ctx.var_all) < MIN_SPEND_DAYS:
            ctx.planned_daily = stated
    e = snap.essential
    if e.value_minor is not None:
        ctx.essential, ctx.living = e.value_minor / 100, e.living_minor / 100
    return ctx


def context_for(db: Session, user: User) -> Context:
    """The context of the user's today."""
    return build_context(db, user, app_today(user))


def _planned_dues(snap) -> list[Due]:
    """Planned expenses still to be paid, as the daily limit counts them: the current occurrence by what is left of it,
    later occurrences of a yearly item in full (a year or so ahead, more than any forecast looks)."""
    from app.models import Goal
    from app.services.planned import next_year

    until = snap.as_of + timedelta(days=400)
    # the money of a sinking fund on its own account lies outside the pool the forecast starts from (a goal's account is
    # not spendable; money set aside by word is held out of the pool as well), so the current occurrence is paid from it and takes from the pool only the rest
    covered: dict[int, int] = {}
    for f in snap.sinking_funds:
        g = snap.db.get(Goal, f.goal_id)
        if g is not None and g.account_id is not None:
            covered[f.planned_id] = f.saved_minor
        elif g is not None and (held := snap.word_held_by_goal.get(g.id, 0)) > 0:
            covered[f.planned_id] = held  # set aside by word: left out of the pool above, so it pays its part
    out = []
    for p in snap.planned:
        if p.direction != "expense":
            continue
        if (left := snap.planned_left_minor(p)) > 0:
            if (rest := left - covered.get(p.id, 0)) > 0:
                out.append(Due(p.name, p.due_on, rest / 100, p.currency))
        if p.repeat == "yearly":
            amount, on = snap.planned_amount_minor(p) / 100, next_year(p.due_on)
            while on <= until:
                if on > snap.as_of:
                    out.append(Due(p.name, on, amount, p.currency))
                on = next_year(on)
    return out
