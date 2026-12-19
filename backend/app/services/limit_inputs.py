"""What the daily limit counts (layer 1 of research/safe-limit/spec-v2.md): the needs a day, the order of the payments,
overdue debt, the reserve on foreign money, a payout that did not come, the horizon of an irregular income, and the
tags that choose the words. The arithmetic is services/safe_to_spend; nothing here changes it. A new situation is a new
rule here.

Needs a day, the first that is known: what the user stated («Ежедневные потребности»), the history of food, transport and
mobile bills, the subsistence minimum. The minimum is a fallback and a floor, never shown as a norm."""
import re
from dataclasses import dataclass
from datetime import date, timedelta
from fractions import Fraction
from statistics import mean, pstdev

from sqlalchemy import select

from app.core.errors import ApiError
from app.models import Obligation, SystemVariable
from app.services import analytics, basis, fx, sysvars
from app.services import safe_to_spend as sts_svc
from app.services.ledger import add_months, month_key

NEED_CATEGORIES = {"food", "transport"}
MOBILE = re.compile(r"\b(beeline|билайн|kcell|кселл|activ|актив|tele2|теле2|altel|алтел)\b", re.IGNORECASE)
WINDOW_DAYS, ENOUGH_DAYS = 60, 14  # days of history behind the needs; fewer days with data: not enough

# key -> (default, title, unit, lowest, highest)
VARIABLES: dict[str, tuple[float, str, str | None, float, float]] = {
    "limit.pm_monthly.2026": (50_851, "Дневной лимит: прожиточный минимум 2026 года", "₸ в месяц", 1, 10_000_000),
    "limit.pm_monthly.2027": (55_173, "Дневной лимит: прожиточный минимум 2027 года", "₸ в месяц", 1, 10_000_000),
    "limit.floor_pm_share": (0.5, "Дневной лимит: нижняя граница нужд, доля прожиточного минимума", None, 0, 1),
    "limit.tight_share": (0.3, "Дневной лимит: «впритык», если свободно меньше этой доли нужд", None, 0, 5),
    "limit.pay_heavy": (0.5, "Дневной лимит: тяжёлые платежи, доля дохода", None, 0, 5),
    "limit.housing_warn": (0.4, "Дневной лимит: тяжёлое жильё, доля дохода", None, 0, 5),
    "limit.irregular_cv": (0.4, "Дневной лимит: нерегулярный доход, разброс за 6 месяцев больше", None, 0, 10),
    "limit.irregular_days": (14, "Дневной лимит: срок при нерегулярном доходе", "дн.", 7, 30),
    "income.grace_days": (3, "Дневной лимит: сколько ждать выплату после срока", "дн.", 0, 30),
    "fx.buffer": (0.03, "Дневной лимит: запас на курс для платежей в валюте", None, 0, 1),
}


def _number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def settings(db) -> dict[str, float]:
    """The variables of the limit; a missing or unusable value is the default. Minimums of later years are kept too."""
    rows = {k: v for prefix in ("limit.", "income.grace_days", "fx.buffer") for k, v in sysvars.get_many(db, prefix).items()}
    out = {k: d for k, (d, *_rest) in VARIABLES.items()}
    for k, v in rows.items():
        if not _number(v):
            continue
        lo, hi = VARIABLES[k][3:] if k in VARIABLES else (1, 10_000_000)
        if (k in VARIABLES or k.startswith("limit.pm_monthly.")) and lo <= v <= hi:
            out[k] = v
    return out


def check_variable(db, key: str, value) -> None:
    """Called by the admin's PUT /admin/variables/{key}."""
    if key in VARIABLES:
        _d, title, _u, lo, hi = VARIABLES[key]
        if not _number(value) or not lo <= value <= hi:
            raise ApiError(422, f"{title}: число от {lo} до {hi}")


def ensure_variables(db) -> None:
    """Writes the defaults once, so the admin sees them in /admin. An existing value is never touched."""
    have = set(db.scalars(select(SystemVariable.key).where(SystemVariable.key.in_(VARIABLES))))
    for key, (value, title, unit, _lo, _hi) in VARIABLES.items():
        if key not in have:
            sysvars.put(db, key, value, None, category="threshold", title_ru=title, unit=unit,
                        note="значение по умолчанию, research/safe-limit/spec-v2.md")
    db.commit()


def minimum_daily(cfg: dict[str, float], on: date) -> Fraction:
    """The subsistence minimum a day in minor units: of the year, else of the latest year before it."""
    years = {int(k.rsplit(".", 1)[1]): v for k, v in cfg.items()
             if k.startswith("limit.pm_monthly.") and k.rsplit(".", 1)[1].isdigit()}
    year = max((y for y in years if y <= on.year), default=min(years))
    return Fraction(round(years[year] * 100), 30)


# ---- needs a day
@dataclass(frozen=True)
class Needs:
    source: str  # stated | history | minimum | payments (everyday spending is kept as payments only)
    per_day: Fraction  # minor units; for `stated` the day's own amount is read from the snapshot
    days: int = 0  # days with data behind the history


def everyday_refs(s) -> set[str]:
    """Payments that are needs: everyday spending kept as a payment, and the ones a stated need points to."""
    return ({f"ob_{o.id}" for o in s.obligations if o.confirmed and basis.is_everyday_payment(s, o, s.month)}
            | {n.covered_by for n in s.needs if s._covered(n)})


def needs(s) -> Needs:
    if s.needs:
        return Needs("stated", s.need_on(s.as_of))
    if any(o.confirmed and o.active_in(s.month) and basis.is_everyday_payment(s, o, s.month) for o in s.obligations):
        return Needs("payments", Fraction(0))  # the same food would be taken off twice
    from app.services import money_plan

    cfg = s.limit_settings
    minimum = minimum_daily(cfg, s.as_of)
    start, end = s.as_of - timedelta(days=WINDOW_DAYS), s.as_of - timedelta(days=1)
    days = len(money_plan.covered_days(s, start, end))
    if days < ENOUGH_DAYS:
        return Needs("minimum", minimum, days)
    total = sum(v or 0 for _, v, _ in money_plan.everyday_ops(
        s, start, end, want=lambda t: t.category_id in NEED_CATEGORIES or MOBILE.search(t.merchant) is not None))
    floor = minimum * Fraction(str(cfg["limit.floor_pm_share"]))
    return Needs("history", max(Fraction(total, days), floor), days)


# ---- payments
def _loan_level(name: str) -> int:
    n = name.lower()
    if "ипотек" in n:
        return 1
    if any(w in n for w in ("залог", "автокредит", "авто кредит")):
        return 2
    return 4 if any(w in n for w in ("микро", "мфо", "займ", "заём")) else 3


def level(o: Obligation) -> int:
    """The place of a payment when the money does not cover all of them (0 is given by `levels`)."""
    n = o.name.lower()
    if o.kind in ("rent", "utility", "tax") or "алимент" in n or "исполнительн" in n:
        return 1
    if o.kind in ("credit", "installment"):
        return _loan_level(n)
    return 3 if o.kind == "education" else 5


def levels(s) -> dict[str, int]:
    out = {f"ob_{o.id}": level(o) for o in s.obligations}
    out |= {f"pl_{p.id}": 3 if p.mandatory else 5 for p in s.planned}
    return out | dict.fromkeys(everyday_refs(s), 0)


def with_buffer(s, minor: int, currency: str | None) -> int:
    """A payment in a foreign currency with a reserve for the rate."""
    if (currency or "KZT") == "KZT" or not minor:
        return minor
    return round(minor * (1 + Fraction(str(s.limit_settings["fx.buffer"]))))


def overdue(s) -> list[sts_svc.Payment]:
    """Overdue debt by the bank's certificate: due today. What was paid on the loan after the certificate lowers it."""
    out = []
    for o in s.obligations:
        if not o.confirmed or not o.overdue_minor:
            continue
        paid = sum(abs(s.tenge(p.transaction) or 0) for p in s.paid_links
                   if p.obligation.id == o.id and o.certificate_on and s.day(p.transaction) > o.certificate_on)
        left = with_buffer(s, fx.kzt(s.db, o.overdue_minor, o.currency), o.currency) - paid
        if left > 0:
            out.append(sts_svc.Payment(s.as_of, left, f"{o.name}: просрочка", f"ob_{o.id}", overdue=True))
    return out


# ---- income
def irregular(s) -> bool:
    """Monthly income of the last six full months differs a lot (at least three months with money)."""
    first = s.as_of.replace(day=1)
    got = []
    for k in range(1, 7):
        a = add_months(first, -k)
        got.append(analytics.received_income(s.db, s.user, a, add_months(a, 1) - timedelta(days=1)))
    while got and not got[-1]:  # months before the history starts say nothing
        got.pop()
    return sum(1 for v in got if v) >= 3 and pstdev(got) / mean(got) > s.limit_settings["limit.irregular_cv"]


def no_income_days(s) -> int:
    """The horizon when no confirmed payout is ahead."""
    if s.pay_days:
        return sts_svc.NO_INCOME_DAYS  # not used: the horizon ends at the payout
    return int(s.limit_settings["limit.irregular_days"]) if irregular(s) else sts_svc.NO_INCOME_DAYS


# ---- tags: they choose the words and never change a number
def tags(s) -> list[str]:
    st, cfg = s.sts, s.limit_settings
    if st is None:
        return []
    out = []
    if any(p.overdue for p in st.payments):
        out.append("overdue")
    if s.late_incomes:
        out.append("income_late")
    income = s.income_floor_minor
    obs = [o for o in s.obligations if o.confirmed and o.active_in(s.month)]
    month = {o.id: s.obligation_month_minor(o, month_key(s.as_of)) for o in obs}
    if income:
        if sum(month.values()) >= cfg["limit.pay_heavy"] * income:
            out.append("payments_heavy")
        home = sum(month[o.id] for o in obs if o.kind == "rent" or (o.kind == "credit" and _loan_level(o.name) == 1))
        if home >= cfg["limit.housing_warn"] * income:
            out.append("housing_heavy")
        small = [o for o in obs if 0 < month[o.id] < income / 10]
        if len(small) >= 5 or sum(o.kind in ("credit", "installment") for o in small) >= 3:
            out.append("many_small")
    if st.mode == "normal" and st.safe_daily_minor < cfg["limit.tight_share"] * st.needs_daily_minor:
        out.append("tight")
    return out
