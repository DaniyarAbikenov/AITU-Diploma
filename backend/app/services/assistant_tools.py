"""Read-only tools over the figures the screens already show: the same calculations, as small facts.

This is what a model may be told (ADR-0013). Every tool takes only the signed-in person, from the server, and nothing
from the model: there is no user id to ask for, so another person's data cannot be named. A tool answers with numbers,
dates and fixed words only: never a statement line, a merchant, a description, a card or account number, a name or an
e-mail, and never a name the person typed (a goal, an account, an own category): that text could carry an instruction.
Nothing here writes."""
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import as_of, settings
from app.core.money import to_major
from app.domain import forecast as fc
from app.models import Transaction, User
from app.services import categories, challenge, decisions, subcategories
from app.services.accounts import eff_amount, eff_date, effective_kind
from app.services.ledger import context_for
from app.services.plan_view import money_plan


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    run: Callable[[Session, User], dict]


def _round(x) -> int:
    return round(x)


def _category_names(db: Session, u: User) -> dict[str, str]:
    """Ours only: a category the person made themselves, or renamed, is called «Своя категория»."""
    return {c.id: (c.name if c.user_id is None else "Своя категория") for c in categories.rows(db, u.id)}


def spending_limit(db: Session, u: User) -> dict:
    data = money_plan(u=u, db=db)
    p = data["plan"]
    if p is None:
        return {"known": False}
    out = {"known": True, "mode": p["mode"], "until": p["until"], "liquid": _round(data["liquid"])}
    if p["mode"] == "survival":
        out |= {"runwayDays": p["runwayDays"] or 0, "deficit": _round(p["deficit"])}
    elif p["mode"] == "needs":
        out |= {"limitDaily": _round(p["limitDaily"]), "deficit": _round(p["deficit"])}
    else:
        out |= {"limitDaily": _round(p["limitDaily"]), "committed": _round(p["committed"])}
    return out


def shortfall_risk(db: Session, u: User) -> dict:
    ctx = context_for(db, u)
    if not fc.enough_history(ctx):  # ADR-0003: no chance on a short history
        return {"horizonDays": 90, "known": False, "historyDays": fc.history_days(ctx),
                "needDays": fc.PROBABILITY_MIN_DAYS}
    odds = fc.chances(ctx, u.id, 90, settings.mc_paths)
    m = decisions.metrics(odds.ctx, odds.paths)
    plan = {} if odds.p_plan is None else {"chanceByPlanPercent": round(odds.p_plan * 100), "plannedPerDay": odds.daily_plan}
    return {"horizonDays": 90, "chancePercent": round(odds.p * 100), "spendingPerDay": odds.daily, **plan, "minBalance": _round(m["minBalance"]),
            "minDate": m["minDate"], "firstNegative": m["firstNegative"]}


def month_spending(db: Session, u: User) -> dict:
    today = as_of(u)
    sums: Counter = Counter()
    for x in subcategories.spent(db, u, today.replace(day=1), today):
        if x.category != "savings":
            sums[x.category] += x.amount_minor
    names = _category_names(db, u)
    return {"since": today.replace(day=1).isoformat(), "total": _round(to_major(sum(sums.values()))),
            "top": [{"category": names.get(k, "Своя категория"), "amount": _round(to_major(v))}
                    for k, v in sums.most_common(3)]}


def reserve(db: Session, u: User) -> dict:
    r = money_plan(u=u, db=db)["accounts"]["reserve"]
    if r["days"] is None:
        return {"known": False}
    return {"known": True, "savings": _round(r["savings"]), "days": r["days"],
            "essentialMonth": _round(r["essentialMonth"]), "targetDays": r["targetDays"],
            "missingToTarget": _round(r["missingToTarget"] or 0)}


def saving_suggestion(db: Session, u: User) -> dict:
    offer = challenge.choices(db, u)
    if not offer:
        return {"known": False}
    names = _category_names(db, u)
    c = offer[0]
    return {"known": True, "category": names.get(c["category"], "Своя категория"), "usualPerWeek": _round(c["usual"]),
            "suggestedPerWeek": _round(c["suggested"])}


TOOLS: dict[str, Tool] = {t.name: t for t in (
    Tool("get_spending_limit", "Сколько можно тратить в день и до какой даты, остаток на счетах и платежи до этой даты.",
         spending_limit),
    Tool("get_shortfall_risk", "Шанс уйти в минус за 90 дней по реальным тратам и по плану, самый низкий остаток и дата, когда деньги могут закончиться.",
         shortfall_risk),
    Tool("get_month_spending", "Траты с начала месяца: всего и три самые большие категории.", month_spending),
    Tool("get_reserve", "На сколько дней хватит накоплений и сколько не хватает до цели.", reserve),
    Tool("get_saving_suggestion", "Категория с самыми большими необязательными тратами и лимит на неделю.",
         saving_suggestion),
)}


# Not about the person: the same for everyone, so it takes the question's words and no access check
PUBLIC = {"search_knowledge": "Объяснения в приложении: как считается число, что значит термин, чем отличаются понятия, "
                              "что делать, если данных не хватает."}


def definitions() -> list[dict]:
    """What a provider is told about the tools: a name, a line, and no parameters at all."""
    return [{"name": t.name, "description": t.description, "input_schema": {"type": "object", "properties": {}}}
            for t in TOOLS.values()]


# Operations are for an outside client only (the person's own debugging with an AI), never for the in-app model:
# they are not in TOOLS, so the assistant agent cannot pick them. The two tools are separate scopes, both off by default.
OPS_MAX_DAYS, OPS_MAX_LIMIT = 90, 100
OPS_DEFAULT_DAYS, OPS_DEFAULT_LIMIT = 30, 50


def _clean(text: str) -> str:
    """A statement's place name as plain short text: no line breaks or control characters, so it cannot pose as a
    new paragraph or an instruction block."""
    return " ".join("".join(ch if ch.isprintable() else " " for ch in text).split())[:60]


def _int_arg(args: dict, key: str, default: int, top: int) -> int:
    v = args.get(key, default)
    if isinstance(v, bool) or not isinstance(v, int):
        return default
    return max(1, min(v, top))


def _operations(db: Session, u: User, args: dict, merchants: bool) -> dict:
    today = as_of(u)
    days = _int_arg(args, "days", OPS_DEFAULT_DAYS, OPS_MAX_DAYS)
    limit = _int_arg(args, "limit", OPS_DEFAULT_LIMIT, OPS_MAX_LIMIT)
    first = today - timedelta(days=days - 1)
    rows = db.execute(select(Transaction, eff_date, eff_amount)
                      .where(Transaction.user_id == u.id, Transaction.voided.is_(False), eff_date >= first,
                             eff_date <= today)
                      .order_by(eff_date.desc(), Transaction.id.desc()).limit(limit + 1)).all()
    names = _category_names(db, u)
    out = []
    for t, on, amount in rows[:limit]:
        row = {"date": on.isoformat(), "amount": to_major(amount), "currency": t.currency,
               "category": names.get(t.category_id, "Своя категория"), "kind": effective_kind(t), "source": t.source,
               "needsReview": t.needs_review}
        if merchants:  # a typed-in place is the person's own text: never passed on, like an own category name
            row["merchant"] = _clean(t.merchant or "") if t.source == "import" else "(введено вручную)"
        out.append(row)
    return {"from": first.isoformat(), "to": today.isoformat(), "count": len(out), "more": len(rows) > limit,
            "operations": out}


OPERATIONS: dict[str, str] = {
    "get_operations": "Операции за последние дни (до 90): дата, сумма, категория, тип, источник, ждёт ли проверки. "
                      "Без названий продавцов. Параметры: days (1-90), limit (1-100).",
    "get_operations_with_merchants": "То же, но с названием продавца из выписки (введённые вручную не показываются). "
                                     "Параметры: days (1-90), limit (1-100).",
}


def call_operations(db: Session, u: User, name: str, args: dict) -> dict:
    if name not in OPERATIONS:
        return {"error": "unknown tool"}
    return _operations(db, u, args, merchants=name == "get_operations_with_merchants")


def call(db: Session, u: User, name: str) -> dict:
    """Run one tool for the signed-in person. An unknown name is an error the model reads, not a crash."""
    t = TOOLS.get(name)
    return t.run(db, u) if t else {"error": "unknown tool"}


__all__ = ["OPERATIONS", "TOOLS", "Tool", "call", "call_operations", "definitions"]
