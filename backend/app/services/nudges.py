"""Proactive savings: which payments are heavy, what to put aside from a payout, and the share of the free money the
person's own past suggests (research/proactive-savings, 2.1, 2.2, 0a). Pure arithmetic; every threshold is a system
variable with a temporary default the admin sees and changes in /admin. Money in minor units."""
from dataclasses import dataclass
from datetime import date, timedelta
from statistics import median

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.models import SystemVariable
from app.services import safe_to_spend as sts_svc
from app.services import sysvars
from app.services.goals import ROUND_MINOR

# key -> (temporary default, title in /admin, unit)
VARIABLES = {
    "assistant.nudges": (1, "Накопления: напоминания и план на зарплату (1 — включены)", None),
    "nudge.heavy_pct": (10, "Тяжёлый платёж: остаток не меньше, % месячного дохода", "%"),
    "nudge.heavy_abs_minor": (30_000_00, "Тяжёлый платёж, когда доход неизвестен: от суммы (в тиынах)", None),
    "nudge.horizon_days": (120, "Напоминать о платежах на столько дней вперёд", "дн."),
    "nudge.milestones_days": ([30, 14, 7], "Напоминания за столько дней до платежа", "дн."),
    "nudge.max_per_week": (2, "Подталкиваний в неделю, не больше", None),
    "nudge.snooze_days": (3, "«Напомнить позже»: через столько дней", "дн."),
    "nudge.prob_show_pct": (15, "Показывать вероятность разрыва от", "%"),
    "nudge.max_payout_share_pct": (30, "Взнос не больше этой доли выплаты", "%"),
    "payday.history_periods": (6, "План на зарплату: сколько прошлых периодов смотреть", None),
    "payday.min_periods": (3, "План: меньше спокойных периодов — история мала", None),
    "payday.idle_days": (7, "План: неиспользованный остаток, дней нужд, чтобы предложить больше", "дн."),
    "payday.stretch_pp": (5, "План: ступенька вверх", "п.п."),
    "payday.step_pp": (5, "План: шаг вариантов «осторожно / активнее»", "п.п."),
    "payday.default_share_pct": (20, "План: доля накоплений, пока мало данных", "%"),
    "payday.floor_share_pct": (0, "План: доля накоплений не ниже", "%"),
    "payday.max_share_pct": (50, "План: доля накоплений не выше", "%"),
    "payday.cushion_days": (14, "План: подушка, дней ежедневных нужд", "дн."),
    "payday.min_share_pct": (40, "План: поступление меньше этой доли обычной выплаты — не зарплата", "%"),
}


def ensure_variables(db: Session) -> None:
    for key, (value, title, unit) in VARIABLES.items():
        if db.scalar(select(SystemVariable).where(SystemVariable.key == key)) is None:
            sysvars.put(db, key, value, None, category="threshold", title_ru=title, unit=unit,
                        note="временное значение по умолчанию (проактивные накопления)")
    db.commit()


def var(db: Session, key: str):
    return sysvars.get(db, key, VARIABLES[key][0])


def check_variable(db: Session, key: str, value) -> None:
    """Called by the admin's PUT /admin/variables/{key}."""
    if key not in VARIABLES:
        return
    if key == "nudge.milestones_days":
        if not (isinstance(value, list) and value and all(type(x) is int and x > 0 for x in value)):
            raise ApiError(422, "Список дней, например [30, 14, 7]")
        return
    if type(value) not in (int, float) or value < 0 or (key.endswith("_pct") and value > 100):
        raise ApiError(422, "Неотрицательное число; проценты не больше 100")


def round_up(minor: int) -> int:
    return -(-minor // ROUND_MINOR) * ROUND_MINOR


def is_heavy(left_minor: int, monthly_income_minor: int | None, pct: float, absolute_minor: int) -> bool:
    if left_minor <= 0:
        return False
    if monthly_income_minor:
        return left_minor * 100 >= monthly_income_minor * pct
    return left_minor >= absolute_minor


def payouts_until(today: date, income_days: list[int], due: date, settled: frozenset[date] = frozenset()) -> int:
    """Payouts from the one that has just come (today) up to the payment's day. Without confirmed payout days: the
    months left, as the sinking fund counts them."""
    if not income_days:
        return max(1, (due.year - today.year) * 12 + due.month - today.month)
    days, k, x = sorted(set(income_days)), 1, today
    while True:
        x = min(sts_svc.next_payout(x + timedelta(days=1), d, settled) for d in days)
        if x > due:
            return k
        k += 1


@dataclass(frozen=True)
class Step:
    minor: int  # to put aside from this payout
    full_minor: int  # what the schedule asks
    status: str  # full | partial | none


def payout_step(left_minor: int, payouts: int, free_minor: int, payout_minor: int, max_share_pct: float,
                already_minor: int = 0) -> Step:
    """left ÷ payouts, rounded up to 1 000 ₸; what was already put aside since the payout counts; never more than the
    free money or the share of the payout the admin allows."""
    asked = max(0, min(left_minor + already_minor, round_up(-(-(left_minor + already_minor) // max(1, payouts))))
                - already_minor)
    if asked == 0:
        return Step(0, 0, "full")
    cap = int(payout_minor * max_share_pct / 100)
    can = min(asked, max(0, free_minor), cap if payout_minor > 0 else asked)
    if can >= asked:
        return Step(asked, asked, "full")
    can = can // ROUND_MINOR * ROUND_MINOR
    return Step(can, asked, "partial" if can > 0 else "none")


@dataclass(frozen=True)
class Period:
    """What happened between two payouts, from the operations."""
    free_minor: int  # income − payments − everyday needs
    saved_minor: int
    low_minor: int  # the lowest balance of the period
    end_minor: int  # the balance at its end
    need_day_minor: int
    covered: bool = True  # the statements cover it
    big_oneoff: bool = False


@dataclass(frozen=True)
class Share:
    pct: int
    reason: str  # history | stretch | cut | default
    periods: int  # calm periods it rests on


def suggest_share(history: list[Period], cushion_days: int, min_periods: int, idle_days: int, stretch_pp: int,
                  step_pp: int, default_pct: int, floor_pct: int, max_pct: int) -> Share:
    """The median of what the person put aside in calm periods, a step up when money stayed idle, a step down when
    they mostly went below the cushion."""

    def clamp(v: float) -> int:
        return max(floor_pct, min(max_pct, round(v)))

    usable = [p for p in history if p.covered and not p.big_oneoff]
    calm = [p for p in usable if p.free_minor > 0 and p.low_minor >= p.need_day_minor * cushion_days]
    rates = [min(1.0, p.saved_minor / p.free_minor) for p in calm if p.saved_minor > 0]
    if len(calm) < min_periods or not rates:
        return Share(clamp(default_pct), "default", len(calm))
    base = median(rates) * 100
    idle = sum(1 for p in calm if p.end_minor >= p.need_day_minor * (cushion_days + idle_days))
    if len(usable) - len(calm) > len(calm):
        return Share(clamp(base - step_pp), "cut", len(calm))
    if 2 * idle > len(calm):
        return Share(clamp(base + stretch_pp), "stretch", len(calm))
    return Share(clamp(base), "history", len(calm))
