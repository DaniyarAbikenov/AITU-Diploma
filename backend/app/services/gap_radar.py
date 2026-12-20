"""Early gap radar (variant A): the deterministic money calendar to the second upcoming payday and the first day the
money runs out.

Owner of nothing new in the arithmetic: the first stretch (today → the day before the next payday) is the very
`Snapshot.sts` the daily limit is computed from, the second stretch (that payday → the day before the following one)
is `safe_to_spend.compute` again with the same payments, planned items and needs, and the running balance is
`safe_to_spend.safe_daily` over both stretches with the payday's income added. Income is counted by its lower bound
(`plan_money.inc_low`), as a cautious plan does; only confirmed incomes count. Without a confirmed income the two
stretches are the fixed horizon of the limit (30 days, 14 with an irregular income), twice.

Depth of a gap, against what the stretch it falls in asks for (payments and needs of that stretch):
  small  < radar.small_pct % (default 10)
  medium ≤ radar.deep_pct % (default 50)
  deep   > radar.deep_pct %, or the money is still below zero after the payday that ends the stretch.
The thresholds are system variables (the admin changes them in /admin), read only by `thresholds`.

A Monte Carlo «cautious» signal (P10 below zero while the calendar is not) is not computed here: the forecast starts
from a different pool of money (`gap_pool_minor`, savings included) and builds a 400-day history context, so it would
be neither cheap nor comparable on every overview load.
"""
from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlalchemy import select

from app.core import calclog
from app.core.errors import ApiError
from app.core.money import to_major
from app.domain import safe_to_spend as sts_svc
from app.insights.snapshot import Snapshot
from app.models import SystemVariable
from app.services import limit_inputs, sysvars
from app.services import plan_money as pm

SMALL_VAR, DEEP_VAR = "radar.small_pct", "radar.deep_pct"
SMALL_PCT, DEEP_PCT = 10, 50
MONTHS_GEN = ("января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября",
              "ноября", "декабря")


@dataclass
class Gap:
    day: date  # the first day the money is below zero
    shortfall_minor: int  # how much is missing at the lowest point of that stretch
    level: str  # small | medium | deep
    share_pct: float  # shortfall ÷ what the stretch asks for, %
    stretch_due_minor: int  # payments and needs of the stretch the gap falls in
    lasts: bool  # still below zero after the payday that ends the stretch
    reason: str | None  # the largest payment of that day; None when only needs fall on it
    reason_minor: int
    reason_ref: str | None
    next_income: date | None  # the payday after the gap
    income_kind: str | None  # salary | other


@dataclass
class Radar:
    as_of: date
    until: date
    paydays: list[date]
    balance_minor: int  # money the calendar starts with: the limit's free money
    due: list[int]  # outflows by day, today first
    income: list[int]  # income by day
    gap: Gap | None
    first_until: date  # the end of the limit's horizon (the first stretch)
    funds: list = field(default_factory=list)  # sinking funds that will not be full in time (services/sinking.py)

    @property
    def soon(self) -> bool:
        """The gap falls inside the limit's horizon: before the next payday."""
        return self.gap is not None and self.gap.day <= self.first_until


def thresholds(db) -> tuple[int, int]:
    """(small %, deep %) from the system variables; anything missing or out of order falls back to the defaults."""
    small, deep = sysvars.get(db, SMALL_VAR), sysvars.get(db, DEEP_VAR)
    ok = all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in (small, deep)) and 0 < small < deep <= 100
    return (small, deep) if ok else (SMALL_PCT, DEEP_PCT)


def check_variable(db, key: str, value) -> None:
    """Called by the admin's PUT /admin/variables/{key}: keeps 0 < small < deep ≤ 100."""
    if key not in (SMALL_VAR, DEEP_VAR):
        return
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise ApiError(422, "Порог — число процентов")
    small, deep = thresholds(db)
    small, deep = (value, deep) if key == SMALL_VAR else (small, value)
    if not 0 < small < deep <= 100:
        raise ApiError(422, "Пороги глубины разрыва: 0 < «небольшой» < «глубокий» ≤ 100 %")


def ensure_variables(db) -> None:
    """Writes the defaults once, so the admin sees them in /admin. An existing value is never touched."""
    for key, value, title in ((SMALL_VAR, SMALL_PCT, "Радар разрыва: «небольшой» разрыв меньше, % нужд периода"),
                              (DEEP_VAR, DEEP_PCT, "Радар разрыва: «глубокий» разрыв больше, % нужд периода")):
        if db.scalar(select(SystemVariable).where(SystemVariable.key == key)) is None:
            sysvars.put(db, key, value, None, category="threshold", title_ru=title, unit="%",
                        note="значение по умолчанию из дизайна «Механизм поддержки в тяжёлые периоды»")
    db.commit()


def level_of(shortfall_minor: int, stretch_due_minor: int, lasts: bool, small_pct: float, deep_pct: float) -> tuple[str, float]:
    share = 100.0 if stretch_due_minor <= 0 else shortfall_minor * 100 / stretch_due_minor
    if lasts or share > deep_pct:
        return "deep", share
    return ("small" if share < small_pct else "medium"), share


def paydays(today: date, income_days: list[int], n: int = 2, settled: frozenset[date] = frozenset()) -> list[date]:
    """The next `n` distinct payout dates strictly after today, payouts already received left out."""
    out: set[date] = set()
    for d in set(income_days):
        x = today
        for _ in range(n):
            x = sts_svc.next_payout(x + timedelta(days=1), d, settled)
            out.add(x)
    return sorted(out)[:n]


def _month_after(d: date) -> date:
    return (d.replace(day=1) + timedelta(days=32)).replace(day=1)


def of(s: Snapshot) -> Radar | None:
    """The radar of this snapshot, built once (the smart cards and the notification centre read the same one)."""
    if "_radar" not in s.__dict__:
        s.__dict__["_radar"] = build(s)
    return s.__dict__["_radar"]


def build(s: Snapshot) -> Radar | None:
    """None when the limit itself cannot be computed (no current account with a known balance)."""
    first = s.sts
    if first is None:
        calclog.step("radar", None, note="нет текущих счетов с известным остатком")
        return None
    with calclog.group("radar", note="services/gap_radar.build") as g:
        incomes = s.counted_incomes
        days2 = sorted({*paydays(s.as_of, s.pay_days, settled=s.settled_payouts), *s.delayed_days})[:2]
        start2 = first.until + timedelta(days=1)
        income_on_start2 = sum(pm.inc_low(s.db, i, f"{start2.year}-{start2.month:02d}") for i in incomes
                               if sts_svc.next_payout(s.as_of + timedelta(days=1), i.day_of_month, s.settled_payouts) == start2)
        income_on_start2 += sum(pm.inc_low(s.db, i, f"{i.late_period:%Y-%m}") for i, d in s.delayed_payouts if d == start2)
        one_off = [p for p in s.sts_one_off() if p.due >= start2]
        second = sts_svc.compute(start2, 0, s.pay_days, s.sts_monthly(), one_off,
                                 s.limit_need_on, s.settled_payouts, no_income_days=s.no_income_days, delayed=s.delayed_days,
                                 flexible=limit_inputs.flexible(s))
        balance = s.liquid_minor - s.protected_minor
        due = list(first.due) + list(second.due)
        income = [0] * len(due)
        if incomes or s.delayed_days:
            income[len(first.due)] = income_on_start2
        for d, amount in s.planned_income.items():  # from the day after it comes, as in the limit
            if (k := (d - s.as_of).days + 1) < len(income):
                income[k] += amount
        _add_contributions(s, due)
        calclog.step("calendar", {"from": s.as_of, "until": second.until, "paydays": days2,
                                  "balance": to_major(balance), "incomeOnPayday": to_major(income_on_start2)},
                     inputs={f"{i.name} (#{i.id})": calclog.inp({"day": i.day_of_month, "low": to_major(pm.inc_low(s.db, i, s.month))},
                                                                "confirmed") for i in incomes},
                     rules=["доход — по нижней границе вилки, только подтверждённые выплаты",
                            "первый отрезок — тот же расчёт, что у лимита (Snapshot.sts)"])
        _, _, first_neg = sts_svc.safe_daily(balance, [d - x for d, x in zip(due, income, strict=False)])
        gap = None
        if first_neg is not None:
            gap = _gap(s, first, second, balance, income, first_neg, bool(s.pay_days or s.delayed_days))
        radar = Radar(s.as_of, second.until, days2, balance, due, income, gap, first.until, _behind(s))
        g["output"] = None if gap is None else {"day": gap.day, "shortfall": to_major(gap.shortfall_minor),
                                                "level": gap.level}
    return radar


def _add_contributions(s: Snapshot, due: list[int]) -> None:
    """Next months' contributions to the sinking funds, on the 1st of each month inside the calendar and before the
    payment's month (this month's one is already in the starting money, as the limit protects it)."""
    added = []
    m = _month_after(s.as_of)
    while (i := (m - s.as_of).days) < len(due):
        for f in s.sinking_funds:
            if f.contribution.status == "saving" and (m.year, m.month) < (f.due.year, f.due.month):
                due[i] += f.contribution.monthly_minor
                added.append({"fund": f.name, "day": m, "amount": to_major(f.contribution.monthly_minor)})
        m = _month_after(m)
    if added:
        calclog.step("sinking_contributions", added, note="взносы копилок следующих месяцев в календаре радара")


def _behind(s: Snapshot) -> list[dict]:
    """Funds that will not be full by the payment's date at their pace (goals.outlook), and those whose date passed."""
    out = []
    for f in s.sinking_funds:
        if f.contribution.status == "funded" or (f.on_track and f.contribution.status != "overdue"):
            continue
        out.append({"goalId": str(f.goal_id), "plannedId": str(f.planned_id), "name": f.name, "due": f.due.isoformat(),
                    "target": to_major(f.target_minor), "saved": to_major(f.saved_minor),
                    "pace": to_major(f.pace_minor), "contribution": to_major(f.contribution.monthly_minor),
                    "status": f.contribution.status, "message": fund_message(f)})
    if not s.sinking_funds:
        return out
    calclog.step("sinking_check", [x["name"] for x in out], inputs={
        f"{f.name} (#{f.goal_id})": calclog.inp({"due": f.due, "saved": to_major(f.saved_minor), "pace": to_major(f.pace_minor),
                                                 "onTrack": f.on_track, "status": f.contribution.status})
        for f in s.sinking_funds} or None, note="наберётся ли каждая копилка к дате платежа")
    return out


def fund_message(f) -> str:
    """«Копилка «Обучение» не наберёт 2 000 000 ₸ к 1 сентября: темп 50 000 ₸ в месяц, нужно 223 000 ₸»."""
    if f.contribution.status == "overdue":
        return (f"Срок платежа «{f.name}» прошёл ({day_words(f.due)}), в копилке {_num(f.saved_minor)} ₸ "
                f"из {_num(f.target_minor)} ₸")
    return (f"Копилка «{f.name}» не наберёт {_num(f.target_minor)} ₸ к {day_words(f.due)}: темп {_num(f.pace_minor)} ₸ "
            f"в месяц, нужно {_num(f.contribution.monthly_minor)} ₸")


def _gap(s: Snapshot, first: sts_svc.SafeToSpend, second: sts_svc.SafeToSpend, balance: int,
         income: list[int], first_neg: int, has_income: bool) -> Gap:
    small, deep = thresholds(s.db)
    n1 = len(first.due)
    after_first = balance - sum(first.due) + sum(income[:n1])
    if first_neg < n1:
        stretch, start_balance, got = first, balance, income[:n1]
        lasts = has_income and after_first + sum(income[n1:n1 + 1]) < 0  # with what comes on the payday
    else:
        stretch, start_balance, got = second, after_first, income[n1:]
        lasts = False  # the payday after the second stretch is past the radar's horizon
    shortfall = sts_svc.safe_daily(start_balance, [d - x for d, x in zip(stretch.due, got, strict=False)])[1]
    stretch_due = sum(stretch.due)
    level, share = level_of(shortfall, stretch_due, lasts, small, deep)
    day = s.as_of + timedelta(days=first_neg)
    on_day = sorted((p for p in stretch.payments if p.due == day), key=lambda p: -p.amount_minor)
    top = on_day[0] if on_day else None
    nxt = next((d for d in sorted({*paydays(s.as_of, s.pay_days, 3, s.settled_payouts), *s.delayed_days}) if d > day), None)
    kinds = {i.kind for i in s.confirmed_incomes
             if nxt is not None and sts_svc.next_monthly(day, i.day_of_month) == nxt}
    calclog.step("gap", to_major(shortfall), inputs={
        "day": calclog.inp(day), "stretchDue": calclog.inp(to_major(stretch_due)),
        "share": calclog.inp(round(share, 2)), "lasts": calclog.inp(lasts),
        "thresholds": calclog.inp({"small": small, "deep": deep}, "system")},
        note=f"уровень {level}")
    return Gap(day, shortfall, level, share, stretch_due, lasts, top.name if top else None,
               top.amount_minor if top else 0, top.ref if top else None, nxt,
               ("salary" if "salary" in kinds else "other") if kinds else None)


# ---- words
def _num(minor: int) -> str:
    return f"{minor // 100:,}".replace(",", " ")


def about(minor: int) -> int:
    """«около N ₸»: to the nearest 1 000 ₸ from 10 000 ₸, to the nearest 100 ₸ below; never 0."""
    step = 1000_00 if minor >= 10_000_00 else 100_00
    return max(step, (minor + step // 2) // step * step)


def day_words(d: date, ref: date | None = None) -> str:
    """«16 января»; «19-го» when it is in the month of `ref`."""
    if ref is not None and (d.year, d.month) == (ref.year, ref.month):
        return f"{d.day}-го"
    return f"{d.day} {MONTHS_GEN[d.month - 1]}"


def message(gap: Gap) -> str:
    """«16 января не хватит около 40 000 ₸: в этот день годовая страховка 55 000 ₸, а зарплата придёт 19-го»."""
    head = f"{day_words(gap.day)} не хватит около {_num(about(gap.shortfall_minor))} ₸"
    why = (f": в этот день {gap.reason} {_num(gap.reason_minor)} ₸" if gap.reason
           else " на платежи и ежедневные нужды")
    if gap.next_income is None:
        tail = ", а подтверждённой выплаты до этого дня нет"
    else:
        who = "зарплата" if gap.income_kind == "salary" else "доход"
        tail = f", а {who} придёт {day_words(gap.next_income, gap.day)}"
    return head + why + tail


def out(r: Radar) -> dict:
    g = r.gap
    return {"asOf": r.as_of.isoformat(), "until": r.until.isoformat(), "paydays": [d.isoformat() for d in r.paydays],
            "balance": to_major(r.balance_minor),
            "gap": None if g is None else {
                "date": g.day.isoformat(), "shortfall": to_major(g.shortfall_minor), "about": to_major(about(g.shortfall_minor)),
                "level": g.level, "sharePct": round(g.share_pct, 1), "stretchDue": to_major(g.stretch_due_minor),
                "lasts": g.lasts, "reason": g.reason, "reasonAmount": to_major(g.reason_minor) if g.reason else None,
                "reasonRef": g.reason_ref, "nextIncome": g.next_income.isoformat() if g.next_income else None,
                "message": message(g)},
            "funds": r.funds}


def notification(r: Radar | None) -> dict | None:
    """The `gap_ahead` event of the notification centre (services/notifications.py, `Item` fields): the id names the
    day and the rounded shortfall, so a changed gap is unread again."""
    if r is None or r.gap is None:
        return None
    g = r.gap
    return {"id": f"gap:{g.day.isoformat()}:{about(g.shortfall_minor) // 100}", "kind": "gap_ahead",
            "level": "danger" if r.soon or g.level == "deep" else "warn", "date": g.day.isoformat(), "target": "forecast",
            "facts": {"message": message(g), "shortfall": to_major(g.shortfall_minor), "level": g.level,
                      "reason": g.reason, "reasonAmount": to_major(g.reason_minor) if g.reason else None,
                      "nextIncome": g.next_income.isoformat() if g.next_income else None}}
