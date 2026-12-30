"""Amount rules: the monthly amount of an obligation or a planned item computed from a formula.

Every rule kind compiles to one expression in the safe formula language (app/domain/formula.py). Variables are known
per month; an unknown input (no confirmed income) leaves the amount uncomputed instead of turning it into 0."""
import calendar as cal
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from sqlalchemy import event, select
from sqlalchemy.orm import Session

from app.core.config import as_of
from app.core.money import to_major, to_minor
from app.domain.formula import FormulaError, MissingInput, check, evaluate
from app.domain.months import add_months, month_key
from app.models import AmountOverride, AmountRule, IncomeSource, Obligation, PlannedPayment, User
from app.schemas import RuleInfoOut
from app.services import analytics, fx
from app.services import plan_money as pm

VARIABLES = {
    "days_in_month": "дней в месяце (28–31)",
    "days_left": "дней до конца месяца, включая сегодня (для будущих месяцев — все дни)",
    "income_month": "ожидаемый доход месяца: сумма подтверждённых доходов",
    "income_min": "осторожный доход: нижние границы подтверждённых доходов",
    "income_max": "верхние границы подтверждённых доходов",
    "income_confirmed": "доход, уже пришедший в этом месяце по операциям (для будущих месяцев неизвестен)",
}
INCOME_VARS = {"income_month", "income_min", "income_max"}
KINDS = ("per_day", "percent_income", "percent_of", "fixed_plus", "formula")


def ref_name(target_type: str, target_id: int) -> str:
    return f"{'ob' if target_type == 'obligation' else 'pl'}_{target_id}"


def _money(v: Decimal) -> str:
    q = v.quantize(Decimal("1")) if v == v.to_integral_value() else v
    s = f"{q:,.2f}" if q != q.to_integral_value() else f"{q:,.0f}"
    return s.replace(",", " ").replace(".", ",") + " ₸"


def compile_rule(kind: str, params: dict, expression: str | None = None) -> str:
    """Rule parameters → one formula. Raises ValueError for bad parameters."""
    def num(key: str) -> str:
        try:
            v = Decimal(str(params[key]).replace(",", "."))
        except Exception:
            raise ValueError(f"укажите число: {key}") from None
        if not v.is_finite() or v > 10**12:
            raise ValueError(f"{key}: слишком большое число")
        if v < 0:
            raise ValueError(f"{key} не может быть отрицательным")
        return format(v, "f")

    if kind == "per_day":
        return f"{num('perDay')} * {'days_left' if params.get('days') == 'left' else 'days_in_month'}"
    if kind == "percent_income":
        base = params.get("base", "income_min")
        if base not in ("income_month", "income_min", "income_max", "income_confirmed"):
            raise ValueError("неизвестная база дохода")
        return f"{num('percent')} / 100 * {base}"
    if kind == "percent_of":
        ref = str(params.get("ref", ""))
        if not (ref.startswith("ob_") or ref.startswith("pl_")):
            raise ValueError("выберите платёж, от которого считается процент")
        return f"{num('percent')} / 100 * {ref}"
    if kind == "fixed_plus":
        extra = (params.get("formula") or "0").strip()
        return f"{num('fixed')} + ({extra})"
    if kind == "formula":
        if not expression:
            raise ValueError("введите формулу")
        return expression.strip()
    raise ValueError("неизвестный тип правила")


@dataclass
class Computed:
    amount: Decimal | None
    explanation: str
    estimate: bool
    overridden: bool = False
    missing: str | None = None
    rule: AmountRule | None = None
    warnings: list[str] = field(default_factory=list)


def _incomes(db: Session, user: User) -> list[IncomeSource]:
    return list(db.scalars(select(IncomeSource).where(IncomeSource.user_id == user.id, IncomeSource.confirmed.is_(True),
                                                      IncomeSource.rejected.is_(False))))


def env_for(db: Session, user: User, month: str, today: date, with_refs: bool = True) -> dict[str, Decimal | None]:
    y, m = (int(x) for x in month.split("-"))
    days = cal.monthrange(y, m)[1]
    cur = month_key(today)
    left = days if month > cur else (days - today.day + 1 if month == cur else 0)
    inc = _incomes(db, user)
    env: dict[str, Decimal | None] = {
        "days_in_month": Decimal(days),
        "days_left": Decimal(left),
        "income_month": Decimal(sum(pm.inc_minor(db, i, month) for i in inc)) / 100 if inc else None,
        "income_min": Decimal(sum(pm.inc_low(db, i, month) for i in inc)) / 100 if inc else None,
        "income_max": Decimal(sum(pm.inc_high(db, i, month) for i in inc)) / 100 if inc else None,
        "income_confirmed": None,
    }
    if month <= cur:
        first = date(y, m, 1)
        env["income_confirmed"] = Decimal(analytics.received_income(db, user, first, date(y, m, days))) / 100
    if with_refs:
        for o in db.scalars(select(Obligation).where(Obligation.user_id == user.id, Obligation.rejected.is_(False))):
            c = compute(db, user, "obligation", o.id, month, today, refs=False)
            fixed = Decimal(pm.ob_minor(db, o, month)) / 100
            env[ref_name("obligation", o.id)] = (c.amount if c else fixed) if o.active_in(month) else Decimal(0)
        for p in db.scalars(select(PlannedPayment).where(PlannedPayment.user_id == user.id)):
            c = compute(db, user, "planned", p.id, month, today, refs=False)
            env[ref_name("planned", p.id)] = c.amount if c else Decimal(fx.kzt(db, p.amount_minor, p.currency)) / 100
    return env


def _amount_cache(db: Session, user: User) -> dict:
    """All amount rules and overrides of the user, read once per session. One compute() per item and month used to
    cost two queries each (about 200 per page); any flush of the session drops the cache, so a saved rule is seen at once."""
    cache = db.info.get("amount_cache")
    if cache is None or cache["user"] != user.id:
        rules: dict[tuple[str, int], list[AmountRule]] = {}
        for r in db.scalars(select(AmountRule).where(AmountRule.user_id == user.id)
                            .order_by(AmountRule.valid_from.desc(), AmountRule.id.desc())):
            rules.setdefault((r.target_type, r.target_id), []).append(r)
        overrides = {(o.target_type, o.target_id, o.month): o
                     for o in db.scalars(select(AmountOverride).where(AmountOverride.user_id == user.id))}
        cache = db.info["amount_cache"] = {"user": user.id, "rules": rules, "overrides": overrides}
    return cache


@event.listens_for(Session, "after_flush")
@event.listens_for(Session, "after_soft_rollback")
def _drop_amount_cache(session: Session, _ctx) -> None:
    session.info.pop("amount_cache", None)


def rule_for(db: Session, user: User, target_type: str, target_id: int, month: str) -> AmountRule | None:
    """The version valid in this month (latest valid_from not after it); a 'none' version means no rule."""
    r = next((x for x in _amount_cache(db, user)["rules"].get((target_type, target_id), ()) if x.valid_from <= month), None)
    return None if r is None or r.kind == "none" else r


def explain(kind: str, params: dict, expression: str, env: dict, amount: Decimal) -> str:
    if kind == "per_day":
        days = env["days_left" if params.get("days") == "left" else "days_in_month"]
        return f"{_money(Decimal(str(params['perDay'])))} × {int(days)} дн. = {_money(amount)}"
    if kind == "percent_income":
        base = env.get(params.get("base", "income_min"))
        return f"{params['percent']} % × {_money(base or Decimal(0))} = {_money(amount)}"
    if kind == "percent_of":
        base = env.get(params.get("ref", ""))
        return f"{params['percent']} % × {_money(base or Decimal(0))} = {_money(amount)}"
    return f"{expression} = {_money(amount)}"


def evaluate_rule(kind: str, params: dict, expression: str, env: dict, month: str, today: date) -> Computed:
    try:
        value = evaluate(expression, env)
    except MissingInput as e:
        what = "нужен подтверждённый доход" if e.name.startswith("income") else f"нет значения {e.name}"
        return Computed(None, f"не рассчитано: {what}", estimate=True, missing=e.name)
    if value < 0:
        value = Decimal(0)
    estimate = month > month_key(today) or any(v in expression for v in INCOME_VARS)
    return Computed(value, explain(kind, params, expression, env, value), estimate)


def compute(db: Session, user: User, target_type: str, target_id: int, month: str, today: date,
            refs: bool = True) -> Computed | None:
    """Amount of an item in a month from its override or rule; None when it has neither (the fixed amount applies)."""
    ov = _amount_cache(db, user)["overrides"].get((target_type, target_id, month))
    if ov is not None:
        # entered in the item's currency; every computed amount is in tenge
        item = db.get(Obligation if target_type == "obligation" else PlannedPayment, target_id)
        v = Decimal(fx.kzt(db, ov.amount_minor, item.currency if item else "KZT")) / 100
        return Computed(v, f"задано вручную на {month}: {_money(v)}", estimate=False, overridden=True)
    r = rule_for(db, user, target_type, target_id, month)
    if r is None:
        return None
    env = env_for(db, user, month, today, with_refs=refs)
    if not refs and any(t in r.expression for t in ("ob_", "pl_")):
        return None  # a reference inside a reference is not followed (no cycles)
    c = evaluate_rule(r.kind, r.params, r.expression, env, month, today)
    c.rule = r
    return c


def validate(db: Session, user: User, kind: str, params: dict, expression: str | None) -> str:
    """Compile and check the rule (syntax, known variables and references). Raises ValueError or FormulaError."""
    expr = compile_rule(kind, params, expression)
    names = set(VARIABLES)
    names |= {ref_name("obligation", i) for i in db.scalars(select(Obligation.id).where(Obligation.user_id == user.id))}
    names |= {ref_name("planned", i) for i in db.scalars(select(PlannedPayment.id).where(PlannedPayment.user_id == user.id))}
    check(expr, names)
    return expr


def months_ahead(today: date, n: int = 3) -> list[str]:
    first = today.replace(day=1)
    return [month_key(add_months(first, i)) for i in range(n)]


__all__ = ["VARIABLES", "KINDS", "FormulaError", "compile_rule", "compute", "validate", "evaluate_rule", "env_for",
           "months_ahead", "rule_for", "ref_name"]


def major(v: Decimal | None):
    return None if v is None else to_major(to_minor(float(v)))


def rule_info(db: Session, u: User, target_type: str, target_id: int, month: str | None = None) -> RuleInfoOut | None:
    """Rule view for an item: this month (or the given one) plus the next two months."""
    today = as_of(u)
    month = month or month_key(today)
    months = months_ahead(today) if month == month_key(today) else [month]
    first = compute(db, u, target_type, target_id, month, today)
    r = rule_for(db, u, target_type, target_id, month)
    if first is None or (r is None and not first.overridden):
        return None
    by_month = {}
    for m in months:
        c = compute(db, u, target_type, target_id, m, today)
        by_month[m] = major(c.amount) if c else None
    return RuleInfoOut(kind=r.kind if r else "formula", params=r.params if r else {}, expression=r.expression if r else "",
                       validFrom=r.valid_from if r else month, amountThisMonth=major(first.amount),
                       explanation=first.explanation, estimate=first.estimate, overridden=first.overridden,
                       missing=first.missing, amountsByMonth=by_month)
