"""Traces: what went into a number, built from the very objects the number itself is computed from.

A trace is read-only and never recomputes with its own formula: `safe_daily` reads `Snapshot.sts`, the balance reads
`account_out`, the goal reads `Goal.saved_minor`. The lines only lay those inputs out and name the source objects, so
the page cannot drift from the figure on the screen (tests pin the two together).

Shape of a trace (amounts in major units, ids as text):
  value, currency, missing[], inputs[], steps[], notes[]
  input: {key, label, op: plus|minus|info, unit, amount|text, date?, note?, ref?, items[]}
  item:  {label, amount?, date?, note?, ref?}
  step:  {label, expr?, unit, amount|text}
  ref:   {type: account|obligation|income|planned|goal|transaction|need|setting, id?, date?}
"""
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import select

from app.core.errors import ApiError
from app.core.money import to_major
from app.insights.snapshot import Snapshot
from app.models import GoalContribution, IncomeAllocation, Transaction
from app.services import accounts as acc_svc
from app.services import safe_to_spend as sts_svc

SOURCE_WORDS = {"statement": "из выписки", "manual": "введён вручную"}


def ref(kind: str, id_: object = None, date: str | None = None) -> dict:
    return {"type": kind, "id": None if id_ is None else str(id_), "date": date}


def money(minor: int) -> float | int:
    return to_major(minor)


def item(label: str, minor: int | None = None, date: date | None = None, note: str | None = None, to: dict | None = None) -> dict:
    return {"label": label, "amount": None if minor is None else money(minor),
            "date": date.isoformat() if date else None, "note": note, "ref": to}


def line(key: str, label: str, op: str, minor: int | None = None, items: list[dict] | None = None, note: str | None = None,
         date: date | None = None, unit: str = "money", text: str | None = None, to: dict | None = None) -> dict:
    return {"key": key, "label": label, "op": op, "unit": unit, "amount": None if minor is None else money(minor),
            "text": text, "note": note, "date": date.isoformat() if date else None, "ref": to, "items": items or []}


def step(label: str, minor: int | None = None, expr: str | None = None, unit: str = "money", text: str | None = None) -> dict:
    return {"label": label, "expr": expr, "unit": unit, "amount": None if minor is None else money(minor), "text": text}


@dataclass
class Trace:
    value: float | int | None
    currency: str = "KZT"
    missing: tuple[str, ...] = ()
    inputs: list[dict] | None = None
    steps: list[dict] | None = None
    notes: list[str] | None = None
    subject: str | None = None  # the object a parametrised number is about


MONTHS = ("январь", "февраль", "март", "апрель", "май", "июнь", "июль", "август", "сентябрь", "октябрь", "ноябрь", "декабрь")


def num(minor: int) -> str:
    """Whole tenge with thin groups, for text that has to read like the numbers on the screen."""
    return f"{round(minor / 100):,}".replace(",", "\u00a0").replace("-", "−")


def month_name(key: str) -> str:
    return f"{MONTHS[int(key[5:7]) - 1]} {key[:4]}"


def _plural_days(n: int) -> str:
    if n % 10 == 1 and n % 100 != 11:
        return f"{n} день"
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return f"{n} дня"
    return f"{n} дней"


def _own_ref(prefix: str, raw: str) -> dict:
    """ref of a payment source «ob_5» / «pl_3» used by the limit."""
    return ref("obligation" if prefix == "ob" else "planned", raw)


def safe_daily(s: Snapshot, _: str | None) -> Trace:
    st = s.sts
    if st is None:
        return Trace(None, missing=("accounts",))
    liquid = s.liquid_minor or 0
    accounts = [a for a in s.usable_accounts if a.kind in ("current", "cash")]
    liquid_items = [item(f"{a.bank} · {a.name}", s.available_kzt_minor(a), to=ref("account", a.id)) for a in accounts]

    held = [item("Свой неприкосновенный остаток", int(s.th.bufferMinor), to=ref("setting", "insights"))] if s.th.bufferMinor else []
    for r in s.db.scalars(select(IncomeAllocation).where(IncomeAllocation.user_id == s.user.id,
                                                         IncomeAllocation.status == "confirmed")):
        held += [item(x["name"], x["amountMinor"], note="часть выплаты, отложенная вами",
                      to=ref("transaction", r.transaction_id)) for x in r.items]

    payments = [item(p.name, p.amount_minor, p.due, to=_own_ref(*p.ref.split("_", 1)) if "_" in p.ref else None)
                for p in st.payments]

    needs = []
    for n in s.needs:
        if s._covered(n):
            needs.append(item(n.name, 0, note="уже есть в платежах, второй раз не вычитается", to=ref("need", n.id)))
            continue
        total = sum(s.need_per_day(n, s.as_of + timedelta(days=i))
                    for i in range(st.days))
        per_day = s.need_per_day(n, s.as_of)
        needs.append(item(n.name, round(total), note=f"{num(round(per_day))} ₸ в день × {_plural_days(st.days)}",
                          to=ref("need", n.id)))

    free = liquid - s.protected_minor
    inputs = [
        line("liquid", "Текущие счета и наличные", "plus", liquid, liquid_items, note="только доступные деньги"),
        line("held", "Отложено", "minus", s.protected_minor, held),
        line("payments", "Подтверждённые платежи в горизонте", "minus", st.committed_minor, payments),
    ]
    if s.needs:
        inputs.append(line("needs", "Ежедневные нужды", "minus", st.needs_minor, needs))
    inputs.append(line("horizon", "Горизонт", "info", unit="text",
                       text=f"{_plural_days(st.days)}, до {st.until.strftime('%d.%m.%Y')} включительно",
                       note=("до дня перед ближайшей подтверждённой выплатой" if st.horizon == "income"
                             else "подтверждённых выплат нет, считаем до конца месяца")))

    steps = [step("Свободные деньги", free, expr="счета − отложено")]
    tight = sts_svc.tightest_day(free, st.due)
    notes = ["Лимит — предварительный: платежи и нужды вычтены заранее, а любая трата вне плана его уменьшит."]
    if tight is not None:
        i, left = tight
        steps.append(step(f"Самый тесный день — {(s.as_of + timedelta(days=i)).strftime('%d.%m')}, "
                          f"день {i + 1} из {st.days}", left, expr="свободные деньги − платежи и нужды до этого дня"))
        steps.append(step("Делим на число дней до него", max(0, left) // (i + 1), expr=f"{num(left)} ÷ {i + 1}"))
    steps.append(step("Округляем вниз до целого тенге — это лимит в день", st.safe_daily_minor))
    if st.deficit_minor:
        notes.append(f"Денег не хватает на {num(st.deficit_minor)} ₸: платежи и нужды больше свободных денег"
                     + (f", первый день дефицита — {st.first_deficit_day.strftime('%d.%m')}." if st.first_deficit_day else "."))
    return Trace(money(st.safe_daily_minor), inputs=inputs, steps=steps, notes=notes)


def account_balance(s: Snapshot, ref_id: str | None) -> Trace:
    a = next((x for x in s.accounts if str(x.id) == ref_id), None)
    if a is None:
        raise ApiError(404, "Счёт не найден")
    v = s.account_views[a.id]
    subject = f"{a.bank} · {a.name}"
    if not v.balanceKnown:
        return Trace(None, a.currency, ("balance",), subject=subject)
    since = v.balanceAsOf
    manual = [t for t in s.db.scalars(select(Transaction).where(
        Transaction.account_id == a.id, Transaction.source == "manual", Transaction.voided.is_(False)))
        if acc_svc.tx_date(t).isoformat() > since]
    base = a.balance_minor
    inputs = [line("base", "Известный остаток", "plus", base, note=SOURCE_WORDS.get(v.balanceSource or "", None),
                   date=date.fromisoformat(since), to=ref("account", a.id))]
    if manual:
        inputs.append(line("manual", "Операции, добавленные вручную после этой даты", "plus",
                           sum(acc_svc.tx_amount(t) for t in manual),
                           [item(t.merchant or "Операция", acc_svc.tx_amount(t), acc_svc.tx_date(t),
                                 to=ref("transaction", t.id, acc_svc.tx_date(t).isoformat())) for t in manual]))
    notes = ["Операции из выписки уже учтены в остатке выписки и не прибавляются второй раз."]
    if v.frozenAmount:
        inputs.append(line("frozen", f"Заморожено до {v.frozenUntil}", "info", round(v.frozenAmount * 100),
                           note="входит в остаток, но недоступно для трат"))
        notes.append(f"Доступно сейчас: {num(round(v.availableBalance * 100))} {a.currency}.")
    if a.currency != "KZT" and v.rate:
        notes.append(f"В тенге по курсу {v.rate} на {v.rateDate}: {v.currentBalanceKzt} ₸.")
    return Trace(v.currentBalance, a.currency, inputs=inputs, steps=[], notes=notes, subject=subject)


def reserve_days(s: Snapshot, _: str | None) -> Trace:
    sav, ess = s.savings_available_minor, s.essential_minor
    missing = tuple(m for m, bad in (("savings", sav is None), ("needs", ess is None or ess <= 0)) if bad)
    if missing:
        return Trace(None, "days", missing)
    accounts = [a for a in s.usable_accounts if a.kind in ("savings", "deposit")]
    e = s.essential
    notes = [{"manual": "Обязательные расходы заданы вручную.", "fallback": "Автоматический расчёт неполный, взято введённое значение."}
             .get(e.source, "Обязательные расходы посчитаны автоматически из платежей, плановых статей и нужд.")]
    inputs = [
        line("savings", "Накопления (доступная часть)", "plus", sav,
             [item(f"{a.bank} · {a.name}", s.available_kzt_minor(a), to=ref("account", a.id)) for a in accounts],
             note="замороженные депозиты не входят"),
        line("essential", "Обязательные расходы месяца", "info", ess,
             [item(x["name"], x["amountMinor"], note=x.get("note")) for x in e.items]),
    ]
    days = max(0, sav) * 30 // ess
    steps = [step("Накопления × 30", unit="text", text=num(max(0, sav) * 30), expr=f"{num(max(0, sav))} × 30"),
             step("Делим на обязательные расходы месяца и округляем вниз", unit="days", text=f"{days}",
                  expr=f"{num(max(0, sav) * 30)} ÷ {num(ess)}")]
    return Trace(days, "days", inputs=inputs, steps=steps, notes=notes)


def goal_saved(s: Snapshot, ref_id: str | None) -> Trace:
    g = next((x for x in s.goals if str(x.id) == ref_id), None)
    if g is None:
        raise ApiError(404, "Цель не найдена")
    rows = list(s.db.scalars(select(GoalContribution).where(GoalContribution.goal_id == g.id)
                             .order_by(GoalContribution.on, GoalContribution.id)))
    initial = g.saved_minor - sum(c.applied_minor for c in rows)
    inputs = [line("initial", "Начальная сумма при создании цели", "plus", initial, to=ref("goal", g.id))]
    if rows:
        inputs.append(line("contributions", "Взносы", "plus", sum(c.applied_minor for c in rows), [
            item(c.note or ("Перевод между своими счетами" if c.transaction_id else "Записано «по слову»"), c.applied_minor, c.on,
                 note=None if c.transaction_id else "без перевода, по вашему слову",
                 to=ref("transaction", c.transaction_id, c.on.isoformat()) if c.transaction_id else None) for c in rows]))
    left = max(0, g.target_minor - g.saved_minor)
    pct = round(100 * g.saved_minor / g.target_minor) if g.target_minor else 0
    steps = [step("Цель", g.target_minor), step("Осталось накопить", left, expr=f"выполнено {pct}%")]
    notes = [f"Срок цели — {month_name(g.deadline)}, плановый взнос в месяц — {num(g.monthly_minor)} ₸."]
    return Trace(money(g.saved_minor), inputs=inputs, steps=steps, notes=notes, subject=g.name)


BUILDERS = {"safe_daily": safe_daily, "account_balance": account_balance, "reserve_days": reserve_days, "goal_saved": goal_saved}
