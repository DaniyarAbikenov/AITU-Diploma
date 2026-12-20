"""What the daily limit counts (layer 1 of research/safe-limit/spec-v2.md): the needs a day, the order of the payments,
overdue debt, the reserve on foreign money, a payout that did not come, the horizon of an irregular income, and the
tags that choose the words. The arithmetic is domain/safe_to_spend; nothing here changes it. A new situation is a new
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
from app.domain import safe_to_spend as sts_svc
from app.domain.months import add_months, month_key
from app.models import Obligation, SystemVariable
from app.services import accounts as acc_svc
from app.services import analytics, basis, city_level, fx, sysvars
from app.services import plan_money as pm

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
    "limit.gap_share": (0.15, "Дневной лимит: неподтверждённые поступления, доля всех", None, 0, 1),
    "limit.windfall_share": (0.5, "Дневной лимит: разовая сумма, доля месячного дохода", None, 0, 10),
    "limit.rate_gap_pp": (5, "Дневной лимит: кредит дороже вклада на столько п. п.", "п. п.", 0, 100),
    "limit.windfall_live": (0.3, "Дневной лимит: доля разовой суммы, которая идёт в лимит", None, 0, 1),
    "limit.dependent_share": (1.0, "Дневной лимит: нужды иждивенца, доля прожиточного минимума", None, 0, 2),
    "limit.credit_spend_share": (0.2, "Дневной лимит: жизнь в долг, доля трат с кредитной карты", None, 0, 1),
    "limit.alpha": (0.1, "Дневной лимит: доля вариантов будущего, в которых денег может не хватить", None, 0.01, 0.5),
    "limit.fx_daily_sd": (0.006, "Дневной лимит: колебание курса за день (допущение)", None, 0, 0.1),
    "limit.fx_vol_auto": (0, "Дневной лимит: колебание курса по официальным курсам (0 — допущение, 1 — оценка по данным)", None, 0, 1),
    "limit.city_prices": (1, "Дневной лимит: прожиточный минимум с поправкой на цены продуктов в городе (0 — нет, 1 — да)", None, 0, 1),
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
    dependents: int = 0  # people counted on top of the user: only with the minimum, the history already has them
    city: object | None = None  # services/city_level.CityLevel of a minimum-based figure; applied only when switched on
    city_applied: bool = False


def everyday_refs(s) -> set[str]:
    """Payments that are needs: everyday spending kept as a payment, and the ones a stated need points to."""
    return ({f"ob_{o.id}" for o in s.obligations if o.confirmed and basis.is_everyday_payment(s, o, s.month)}
            | {n.covered_by for n in s.needs if s._covered(n)})


def _need_spending(s) -> tuple[set[date], dict[date, int]]:
    """The history behind the needs: days with data of the window and the spending on food, transport and mobile by day."""
    from app.services import money_plan

    start, end = s.as_of - timedelta(days=WINDOW_DAYS), s.as_of - timedelta(days=1)
    by_day: dict[date, int] = {}
    for d, v, _ in money_plan.everyday_ops(
            s, start, end, want=lambda t: t.category_id in NEED_CATEGORIES or MOBILE.search(t.merchant) is not None):
        by_day[d] = by_day.get(d, 0) + (v or 0)
    return money_plan.covered_days(s, start, end), by_day


def needs(s) -> Needs:
    if s.needs:
        return Needs("stated", s.need_on(s.as_of))
    if any(o.confirmed and o.active_in(s.month) and basis.is_everyday_payment(s, o, s.month) for o in s.obligations):
        return Needs("payments", Fraction(0))  # the same food would be taken off twice
    cfg = s.limit_settings
    minimum = minimum_daily(cfg, s.as_of)
    covered, by_day = _need_spending(s)
    days = len(covered)
    if days < ENOUGH_DAYS:
        n = s.user.dependents or 0
        here = city_level.level(s.db, s.user.city, s.as_of)
        on = bool(cfg.get("limit.city_prices")) and here is not None
        per_day = minimum * (1 + n * Fraction(str(cfg["limit.dependent_share"])))
        if on:
            per_day *= Fraction(str(round(here.level, 4)))
        return Needs("minimum", per_day, days, n, here, on)
    total = sum(by_day.values())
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
    if o.limit_level:  # the user's own order wins
        return o.limit_level
    n = o.name.lower()
    if o.kind in ("rent", "utility", "tax", "alimony") or "алимент" in n or "исполнительн" in n:
        return 1
    if o.kind in ("credit", "installment"):
        return _loan_level(n)
    return 3 if o.kind == "education" else 5


def levels(s) -> dict[str, int]:
    out = {f"ob_{o.id}": level(o) for o in s.obligations}
    out |= {f"pl_{p.id}": 3 if p.mandatory else 5 for p in s.planned}
    return out | dict.fromkeys(everyday_refs(s), 0)


def flexible(s) -> frozenset[str]:
    """Payments by choice: a debt to a person without a schedule."""
    return frozenset(f"ob_{o.id}" for o in s.obligations if o.confirmed and o.kind == "private")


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


# ---- tags: they choose the words (services/limit_messages) and never change a number
CUSHION_MONTHS = 3  # savings below this many months of needs are a cushion, not spare money


def tags(s) -> list[str]:
    return list(find(s))


def find(s) -> dict[str, dict]:
    """The tags that are on, each with the figures its message names: name -> (kind, value), kinds in
    limit_messages.words."""
    st, cfg = s.sts, s.limit_settings
    if st is None:
        return {}
    out: dict[str, dict] = {}
    late = max((p for p in st.payments if p.overdue), key=lambda p: p.amount_minor, default=None)
    if late:
        loan = next(o for o in s.obligations if f"ob_{o.id}" == late.ref)
        out["overdue"] = {"overdue": ("minor", late.amount_minor), "overdue_name": ("text", loan.name)}
        if loan.certificate_on:
            out["overdue"]["overdue_on"] = ("on", loan.certificate_on)
    if s.late_incomes:
        source, on = s.late_incomes[0]
        out["income_late"] = {"late_name": ("text", source.name), "late_on": ("on", on)}
    elif s.unproven_alimony:
        out["alimony_wait"] = {"alimony_name": ("text", s.unproven_alimony[0].name)}
    out |= _payment_tags(s, st, cfg)
    minus = min((a for a in s.usable_accounts if a.kind == "current"), key=s.available_kzt_minor, default=None)
    if minus is not None and s.available_kzt_minor(minus) < 0:
        out["on_credit"] = {"overdraft_name": ("text", minus.name), "overdraft": ("minor", -s.available_kzt_minor(minus))}
    for tag, figures in (("defer_all", _defer(s, st, True)), ("defer_part", _defer(s, st, False)), ("data_gap", _data_gap(s, cfg)), ("windfall", _windfall_figures(s)), ("credit_spend", _credit_spend(s, cfg)), ("unplanned", _unplanned(s)), ("trim", _trim(s, st, cfg)),
                         ("savings_vs_debt", _savings_vs_debt(s, cfg))):
        if figures:
            out[tag] = figures
    if st.horizon == "fixed":
        out["irregular" if st.days != sts_svc.NO_INCOME_DAYS else "no_income"] = {}
    if any((o.currency or "KZT") != "KZT" and f"ob_{o.id}" in {p.ref for p in st.payments} for o in s.obligations) or any(
            (p.currency or "KZT") != "KZT" and f"pl_{p.id}" in {x.ref for x in st.payments} for p in s.planned):
        out["currency"] = {}  # no message: a line in the window of the payments
    if st.mode == "normal" and st.safe_daily_minor < cfg["limit.tight_share"] * st.needs_daily_minor:
        out["tight"] = {}
    return out


def _defer(s, st, whole: bool) -> dict | None:
    """The money is short and some payments may be made after the next payout (`Obligation.pay_until`): does that close
    the shortage (`whole`) or a part of it? The limit does not move them: paying early stays the advice."""
    if not st.deficit_minor or st.horizon != "income":
        return None
    until = {f"ob_{o.id}": o.pay_until for o in s.obligations if o.pay_until}
    later = [(p, on) for p in st.payments
             if not p.overdue and (on := sts_svc.deadline(p.due, until.get(p.ref))) > st.until]
    if not later:
        return None
    due = st.net
    for p, _ in later:
        due[(p.due - s.as_of).days] -= p.amount_minor
    left = sts_svc.safe_daily(s.liquid_minor - s.limit_held_minor, due)[1]
    if (left == 0) != whole or left >= st.deficit_minor:
        return None
    names = ", ".join(f"«{p.name}»" for p, _ in later[:2]) + (" и другие" if len(later) > 2 else "")
    out = {"defer_names": ("text", names), "defer_sum": ("minor", sum(p.amount_minor for p, _ in later)),
           "defer_on": ("on", min(on for _, on in later))}
    return out if whole else out | {"defer_left": ("minor", left)}


def _trim(s, st, cfg) -> dict | None:
    """The payments are short: would smaller needs close them? Only by the user's own history: an amount they usually
    spend or have kept to for a whole week, and never below the subsistence minimum. Else how much of the shortage their
    usual spending leaves. The app proposes, the needs are changed by the user."""
    if not st.deficit_minor or s.limit_needs.source not in ("stated", "history"):
        return None
    covered, by_day = _need_spending(s)
    if len(covered) < ENOUGH_DAYS:
        return None
    hundred = 100 * 100  # shown in whole hundreds of tenge
    usual = round(Fraction(sum(by_day.values()), len(covered)) / hundred) * hundred
    lowest = minimum_daily(cfg, s.as_of) * (1 + (s.user.dependents or 0) * Fraction(str(cfg["limit.dependent_share"])))
    balance, pay = s.liquid_minor - s.limit_held_minor, [-x for x in st.incoming]  # payments less planned income
    for p in st.payments:
        pay[(p.due - s.as_of).days] += p.amount_minor
    to = sts_svc.safe_daily(balance, pay)[0] // hundred * hundred  # the most a day with every payment closed
    if to >= lowest:
        out = {"trim_to": ("minor", to)}
        if usual <= to:
            return out | {"trim_usual": ("minor", usual), "trim_stated": ("minor", st.needs_daily_minor)}
        ends = [s.as_of - timedelta(days=1 + 7 * k) for k in range(WINDOW_DAYS // 7)]
        weeks = [[e - timedelta(days=i) for i in range(7)] for e in ends]
        weeks = [sum(by_day.get(d, 0) for d in w) for w in weeks if covered.issuperset(w)]
        kept = sum(v <= 7 * to for v in weeks)
        if kept:
            return out | {"trim_above": ("minor", usual), "trim_weeks": ("text", f"{kept} из {len(weeks)}")}
    if lowest <= usual < st.needs_daily_minor:
        left = sts_svc.safe_daily(balance, [x + usual for x in pay])[1]
        if 0 < left < st.deficit_minor:
            return {"trim_part": ("minor", usual), "trim_left": ("minor", left)}
    return None


def _payment_tags(s, st, cfg) -> dict[str, dict]:
    income = s.income_floor_minor
    obs = [o for o in s.obligations if o.confirmed and o.active_in(s.month)]
    month = {o.id: s.obligation_month_minor(o, month_key(s.as_of)) for o in obs}
    if not income or not obs:
        return {}
    out, total = {}, sum(month.values())
    if total >= cfg["limit.pay_heavy"] * income:
        top = max(obs, key=lambda o: month[o.id])
        out["payments_heavy"] = {"pay_share": ("share", total / income), "top_name": ("text", top.name),
                                 "top_amount": ("minor", month[top.id])}
    home = sum(month[o.id] for o in obs if o.kind == "rent" or (o.kind == "credit" and _loan_level(o.name) == 1))
    if home and home >= cfg["limit.housing_warn"] * income:
        out["housing_heavy"] = {"housing_share": ("share", home / income)}
    small = [o for o in obs if 0 < month[o.id] < income / 10]
    if len(small) >= 5 or sum(o.kind in ("credit", "installment") for o in small) >= 3:
        out["many_small"] = _peak(st)
    return out


def _peak(st) -> dict:
    """The three days in a row with the most money to pay, when at least two payments fall on them."""
    best = max(([p for p in st.payments if 0 <= (p.due - first.due).days <= 2] for first in st.payments),
               key=lambda w: sum(p.amount_minor for p in w), default=[])
    if len(best) < 2 or best[0].due == best[-1].due:
        return {}
    return {"peak_from": ("on", best[0].due), "peak_to": ("on", best[-1].due), "peak_count": ("text", len(best)),
            "peak_sum": ("minor", sum(p.amount_minor for p in best))}


def _data_gap(s, cfg) -> dict | None:
    """Three full months: income beyond the confirmed sources, or spending above all the income."""
    if not s.confirmed_incomes:
        return None
    first = s.as_of.replace(day=1)
    rows = analytics.months(s.db, s.user, {month_key(add_months(first, -k)) for k in (1, 2, 3)}).values()
    if not all(m.income for m in rows):
        return None  # a month without data says nothing
    got = [analytics.received_income(s.db, s.user, a, add_months(a, 1) - timedelta(days=1))
           for a in (add_months(first, -k) for k in (1, 2, 3))]
    planned = sum(pm.inc_minor(s.db, i, s.month) for i in s.confirmed_incomes)
    extra = sum(got) - 3 * planned
    if extra > 0 and extra >= cfg["limit.gap_share"] * sum(got):
        return {"extra_income": ("minor", extra // 3)}
    if all(m.expense >= 1.1 * m.income for m in rows):
        return {"overspend": ("minor", sum(m.expense - m.income for m in rows) // 3)}
    return None


def _find_windfall(s, cfg):
    """A big one-off income of the last 30 days: not linked to a source, not named like one, far from the paydays, and
    nothing came from that payer in the months before."""
    from app.services import income_links

    floor = s.income_floor_minor
    if not floor:
        return None
    start = s.as_of - timedelta(days=30)
    linked = {r.link.transaction_id for r in income_links.receipts(s.db, s.user)}
    names = {i.name.strip().lower() for i in s.incomes}
    earned = [t for t in s.cashflow_any(start - timedelta(days=90), s.as_of)
              if analytics.is_received_income(t.user_kind, t.category_id, s.tenge(t) or 0)]
    before = {t.merchant.strip().lower() for t in earned if s.day(t) < start}
    near = lambda d, n: min(abs(d.day - n), 31 - abs(d.day - n)) <= 7  # noqa: E731
    found = [t for t in earned if s.day(t) >= start and t.id not in linked
             and t.merchant.strip().lower() not in names | before
             and not any(near(s.day(t), i.day_of_month) for i in s.confirmed_incomes)
             and s.tenge(t) >= cfg["limit.windfall_share"] * floor]
    if not found:
        return None
    return max(found, key=s.tenge)


def windfall(s) -> tuple | None:
    """(the operation, minor units of it the limit holds back until the user decides). The money first closes what is
    short without it (overdue debt included), then fills the cushion; of the rest a share goes to the limit. What the
    user has already moved to own savings is taken off the held part. Nothing is held when the user asked so."""
    cfg = s.limit_settings
    t = None if s.liquid_minor is None else _find_windfall(s, cfg)
    if t is None or t.windfall_include:
        return None if t is None else (t, 0)
    got = s.tenge(t)
    liquid = {a.id for a in s.usable_accounts if acc_svc.is_liquid(a, s.goal_account_ids)}
    moved = max(0, -sum(s.tenge(x) or 0 for x in s.transactions if x.account_id in liquid and s.day(x) >= s.day(t)
                        and (x.savings_topup or s.is_own_transfer(x))))
    base = s._sts(without_minor=max(0, got - moved))
    pool = max(0, got - base.deficit_minor)
    saved = sum(s.available_kzt_minor(a) for a in s.usable_accounts
                if acc_svc.is_saving(a) and not acc_svc.for_goal(a, s.goal_account_ids))
    cushion = min(pool, max(0, CUSHION_MONTHS * 30 * base.needs_daily_minor - max(0, saved - moved)))
    live = round((pool - cushion) * Fraction(str(cfg["limit.windfall_live"])))
    return t, max(0, pool - live - moved)


def _windfall_figures(s) -> dict | None:
    if s.windfall is None:
        return None
    t, held = s.windfall
    out = {"windfall": ("minor", s.tenge(t)), "windfall_on": ("on", s.day(t))}
    if t.windfall_include:
        return out | {"windfall_all": ("minor", s.tenge(t))}
    if not held:
        return None  # it went to what was short, or the user has put it aside
    out["windfall_held"] = ("minor", held)
    return out | ({"windfall_in": ("minor", s.tenge(t) - held)} if s.tenge(t) > held else {})


def _credit_spend(s, cfg) -> dict | None:
    """A visible part of the last 30 days was paid with the bank's money: spending from cards with a debt on them."""
    debts = {a.id: s.kzt_minor(round(s.account_views[a.id].creditDebt * 100), a.currency) or 0 for a in s.usable_accounts
             if s.account_views[a.id].creditDebt}
    if not debts:
        return None
    total, by = 0, dict.fromkeys(debts, 0)
    for t in s.cashflow_any(s.as_of - timedelta(days=30), s.as_of):
        v = analytics.spending(t.user_kind, s.tenge(t) or 0, t.savings_topup)
        total += v
        if t.account_id in by:
            by[t.account_id] += v
    borrowed = sum(min(max(0, v), debts[a]) for a, v in by.items())
    if total <= 0 or borrowed <= cfg["limit.credit_spend_share"] * total:
        return None
    return {"credit_spent": ("minor", borrowed)}


def _unplanned(s) -> dict | None:
    """The biggest expense of the last two weeks the user marked as a one-off."""
    found = [t for t in s.cashflow_any(s.as_of - timedelta(days=14), s.as_of) if t.unplanned and (s.tenge(t) or 0) < 0]
    if not found:
        return None
    t = min(found, key=s.tenge)
    return {"unplanned_name": ("text", t.merchant), "unplanned_sum": ("minor", -s.tenge(t))}


def _savings_vs_debt(s, cfg) -> dict | None:
    """Savings over the cushion next to a dearer loan. Only with both rates typed by the user: none is guessed."""
    saved = [a for a in s.usable_accounts if a.kind in ("savings", "deposit") and a.id not in s.goal_account_ids]
    rated = [a for a in saved if a.interest_rate is not None]
    loans_ = [(o, left) for o in s.obligations if o.confirmed and o.kind == "credit" and o.interest_rate
              and (left := pm.debt_left_minor(s.db, o))]
    if not saved or len(rated) != len(saved) or not loans_:
        return None
    spare = sum(s.available_kzt_minor(a) for a in saved) - CUSHION_MONTHS * 30 * s.sts.needs_daily_minor
    deposit = max(a.interest_rate for a in rated)
    loan, left = max(loans_, key=lambda x: x[0].interest_rate)
    if spare <= 0 or loan.interest_rate - deposit < cfg["limit.rate_gap_pp"]:
        return None
    base = min(spare, left)
    return {"loan_name": ("text", loan.name), "loan_rate": ("rate", loan.interest_rate), "deposit_rate": ("rate", deposit),
            "rate_base": ("minor", base), "rate_cost": ("minor", round(base * (loan.interest_rate - deposit) / 100))}
