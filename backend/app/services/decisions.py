"""«Проверить идею»: a set of the user's decisions checked by the one forecast engine (SoT-018).

A decision changes only the inputs of the forecast (`Context`), like a shock does: a one-off payment or income on a day,
a new monthly payment or income from a day, an instalment purchase, an early loan repayment. There is no second model
of money here: the balance paths come from `engine/montecarlo.simulate` with the forecast's own seed (common random
numbers, so a difference comes from the decisions, not from noise), the new loan schedule from `services/loans.prepay`
(SoT-014), the index, the cushion and the debt load from `engine/resilience.compute` on the inputs as they stand at the
end of the horizon. Variants are compared side by side.
"""
from dataclasses import dataclass, replace
from datetime import date, timedelta

import numpy as np

from app.domain import montecarlo as mc
from app.domain import resilience as res
from app.domain.context import Context, Due, Ob
from app.domain.income_model import Payout
from app.domain.months import add_months, clamp_day, month_key
from app.services import loans

AHEAD_MONTHS = 36  # months a new or changed monthly payment is laid out for: more than any horizon


class DecisionError(ValueError):
    """A decision that cannot be applied: a loan without a known debt."""
    status = 422


class LoanNotFound(DecisionError):
    """Not one of the user's loans: answered like a missing object (404), as everywhere."""
    status = 404


@dataclass
class LoanInfo:
    """What the engine needs of a user's loan: from services/loans, in tenge minor."""
    id: int
    name: str
    left: int | None  # the debt now; None when the user never typed it
    payment: int  # the planned payment of the current month
    rate_pct: float | None  # yearly, credits only


@dataclass
class Applied:
    ctx: Context
    loans: list[dict]  # per decision index: the early repayment's effect on its loan


def _due_dates(ob: Ob, after: date, months: int) -> list[date]:
    """The obligation's due days after `after`, for `months` months."""
    out = []
    start = after.replace(day=1)
    for k in range(months + 1):
        m = add_months(start, k)
        d = m.replace(day=clamp_day(m.year, m.month, ob.day))
        if d > after:
            out.append(d)
    return out


def _payments_before(ctx: Context, ob: Ob, on: date) -> int:
    """Planned payments of a loan still due between today and `on` (the repayment's day)."""
    return sum(1 for d in _due_dates(ob, ctx.as_of, AHEAD_MONTHS) if d < on and ob.due(month_key(d)) > 0)


payments_before = _payments_before


def _monthly(name: str, kind: str, day: int, start: date, amount: float, months: int | None) -> Ob:
    ob = Ob(name, kind, 0.0, day)
    for i, d in enumerate(_due_dates(ob, start - timedelta(days=1), AHEAD_MONTHS)):
        if months is None or i < months:
            ob.left[month_key(d)] = amount
    return ob


def apply(ctx: Context, decisions: list[dict], loan_info: dict[int, LoanInfo], usd: float | None = None) -> Applied:
    """The forecast's inputs with the decisions in; `decisions` are dicts of schemas.DecisionIn, enabled ones only,
    each with its `index` in the user's list."""
    obligations = [replace(o, left=dict(o.left)) for o in ctx.obligations]
    planned = list(ctx.planned)
    payouts = list(ctx.income_payouts)
    loan_out: list[dict] = []
    for d in decisions:
        i = d["index"]
        on = date.fromisoformat(d["date"])
        amount = float(d["amount"])
        name = d.get("name") or ""
        kind = d["type"]
        if kind == "purchase":
            n = int(d.get("months") or 0)
            if n <= 1:
                planned.append(Due(name or "Покупка", on, amount))
            else:  # an instalment: equal parts from the next month on the purchase's day
                obligations.append(_monthly(name or "Рассрочка", "installment", on.day, on + timedelta(days=1), amount / n, n))
        elif kind == "exchange":
            # the forecast counts dollars at today's rate: while they wait to be exchanged there are no tenge for them
            if usd is None:
                raise DecisionError("Нет официального курса USD: сначала дождитесь курсов НБ")
            sold = date.fromisoformat(d.get("until") or d["date"])
            if sold < on:
                raise DecisionError("Обменять доллары раньше, чем они появятся, нельзя")
            first = ctx.as_of + timedelta(days=1)  # today's balance is already known: changes start tomorrow
            tenge = amount * (d.get("rate") or usd)
            planned.append(Due("Доллары ждут обмена", max(on, first), amount * usd))
            payouts.append(Payout("Обмен долларов", "confirmed", tenge, tenge, 1.0, on=max(sold, first)))
        elif kind == "once" and d.get("direction") == "income":
            payouts.append(Payout(name or "Поступление", "confirmed", amount, amount, 1.0, on=on))
        elif kind == "once":
            planned.append(Due(name or "Расход", on, amount))
        elif kind == "monthly" and d.get("direction") == "income":
            months = d.get("months")
            ob = _monthly(name, "other", on.day, on, amount, months)
            for m, v in ob.left.items():
                y, mm = (int(x) for x in m.split("-"))
                payouts.append(Payout(name or "Доход", "confirmed", v, v, 1.0, on=date(y, mm, clamp_day(y, mm, on.day))))
        elif kind == "monthly":
            obligations.append(_monthly(name or "Платёж", "other", on.day, on, amount, d.get("months")))
        elif kind == "prepay":
            lid = int(d["loanId"])
            info = loan_info.get(lid)
            ob = next((o for o in obligations if o.id == lid), None)
            if info is None or ob is None:
                raise LoanNotFound("Кредит не найден")
            if info.left is None:
                raise DecisionError(f"У «{info.name}» не указан остаток долга: без него досрочное погашение не посчитать")
            p = loans.prepay(info.left, info.payment, info.rate_pct, _payments_before(ctx, ob, on), round(amount * 100),
                             d.get("mode") or "term")
            planned.append(Due(f"Досрочно: {ob.name}", on, p.paid / 100))
            for k, due in enumerate(_due_dates(ob, on, AHEAD_MONTHS)):
                left = p.months_after is not None and k >= p.months_after
                ob.left[month_key(due)] = 0.0 if left else p.payment_after / 100
            loan_out.append({"index": i, "loanId": str(lid), "name": info.name, "paid": p.paid / 100,
                             "leftAt": p.left_at / 100, "paymentBefore": p.payment_before / 100,
                             "paymentAfter": p.payment_after / 100, "monthsBefore": p.months_before,
                             "monthsAfter": p.months_after, "interestSaved": (p.interest_before - p.interest_after) / 100})
    return Applied(replace(ctx, obligations=obligations, planned=planned, payouts=payouts), loan_out)


def metrics(ctx: Context, paths: np.ndarray) -> dict:
    """What a set of decisions leads to: the day the median goes below zero, its lowest point, the chance to go below
    zero, the median at the end, and the index, cushion and debt load on the inputs at the end of the horizon."""
    p50 = np.percentile(paths, 50, axis=0)
    days = paths.shape[1] - 1
    neg = np.flatnonzero(p50 < 0)
    low = int(np.argmin(p50))
    end = ctx.as_of + timedelta(days=days)
    p = mc.p_shortfall(paths)
    at_end = replace(ctx, balance=float(p50[-1]), fx_cash=0.0,
                     obligations=[replace(o, amount=o.due(month_key(end))) for o in ctx.obligations])
    r = res.compute(at_end, p)
    return {"firstNegative": (ctx.as_of + timedelta(days=int(neg[0]))).isoformat() if len(neg) else None,
            "minBalance": int(round(p50[low])), "minDate": (ctx.as_of + timedelta(days=low)).isoformat(),
            "endBalance": int(round(p50[-1])), "pShortfall": round(p, 3), "score": r.score,
            "runwayMonths": r.runway_months, "dti": round(r.dti, 4)}


def compare(ctx: Context, seed: int, days: int, n: int, variants: list[list[dict]], loan_info: dict[int, LoanInfo],
            usd: float | None = None) -> list[dict]:
    """Each variant on the same paths' seed: a difference between two of them comes from the decisions, not noise."""
    out = []
    for decisions in variants:
        on = [{**d, "index": i} for i, d in enumerate(decisions) if d.get("enabled", True)]
        applied = apply(ctx, on, loan_info, usd)
        paths = mc.simulate(applied.ctx, days, n, seed)
        out.append({"result": metrics(applied.ctx, paths), "loans": applied.loans,
                    "points": mc.percentile_points(ctx, paths)})
    return out


def loan_table(db, user) -> dict[int, LoanInfo]:
    """The user's loans as the engine needs them: the debt, payment and rate from services/loans (SoT-014)."""
    from sqlalchemy import select

    from app.core.config import as_of
    from app.models import Obligation
    from app.services import plan_money as pm

    month = month_key(as_of(user))
    parts = loans.allocate(db, user)
    out = {}
    for o in db.scalars(select(Obligation).where(Obligation.user_id == user.id, Obligation.rejected.is_(False),
                                                 Obligation.kind.in_(loans.LOAN_KINDS))).all():
        b = loans.balance(db, user, o, parts)
        pay = loans.due_minor(db, user, o, month) or pm.ob_minor(db, o, month)
        out[o.id] = LoanInfo(o.id, o.name, b.value, pay, o.interest_rate if o.kind == "credit" else 0)
    return out
