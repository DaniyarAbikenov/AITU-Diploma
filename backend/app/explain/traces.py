"""Traces: what went into a number, built from the very objects the number itself is computed from.

A trace is read-only and never recomputes with its own formula: `safe_daily` reads `Snapshot.sts`, the balance reads
`account_out`, the goal reads `Goal.saved_minor`. The lines only lay those inputs out and name the source objects, so
the page cannot drift from the figure on the screen (tests pin the two together).

Shape of a trace (amounts in major units, ids as text):
  value, currency, missing[], inputs[], steps[], notes[]
  input: {key, label, op: plus|minus|info, unit, amount|text, date?, note?, ref?, items[]}
  item:  {label, amount?, date?, note?, ref?}
  step:  {label, expr?, unit, amount|text}
  ref:   {type: account|obligation|income|planned|goal|transaction|need|setting|asset, id?, date?}
"""
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import select

from app.core.errors import ApiError
from app.core.money import to_major
from app.engine import income_model
from app.insights.snapshot import Snapshot
from app.models import GoalContribution, IncomeAllocation, Transaction
from app.services import accounts as acc_svc
from app.services import safe_to_spend as sts_svc
from app.stress import debts as debts_eng
from app.stress import engine as stress_eng
from app.stress import service as stress_svc
from app.services import plan_money as pm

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
    """Tenge to one decimal with thin groups, for text that has to read like the numbers on the screen."""
    return f"{round(minor / 100, 1):,.1f}".removesuffix(".0").replace(",", "\u00a0").replace(".", ",").replace("-", "−")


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
    days = s.reserve_days()
    steps = [step("Накопления × 30", unit="text", text=num(max(0, sav) * 30), expr=f"{num(max(0, sav))} × 30"),
             step("Делим на обязательные расходы месяца и округляем вниз", unit="days", text=f"{days}",
                  expr=f"{num(max(0, sav) * 30)} ÷ {num(ess)}")]
    return Trace(days, "days", inputs=inputs, steps=steps, notes=notes)


def goal_saved(s: Snapshot, ref_id: str | None) -> Trace:
    g = next((x for x in s.goals if str(x.id) == ref_id), None)
    if g is None:
        raise ApiError(404, "Цель не найдена")
    if g.account is not None:
        return _goal_from_account(s, g)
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


def _goal_from_account(s: Snapshot, g) -> Trace:
    """A goal linked to an account: the saved amount is that account's balance, read as the account screen reads it."""
    a = g.account
    label = f"Остаток счёта {a.bank} · {a.name}"
    if g.balance_as_of is None:
        return Trace(None, missing=("balance",), subject=g.name,
                     inputs=[line("account", label, "plus", None, to=ref("account", a.id),
                                  note="остаток счёта неизвестен: укажите его в профиле или загрузите выписку")])
    on = date.fromisoformat(g.balance_as_of)
    note = None if a.currency == "KZT" else f"в тенге по курсу НБ РК, счёт в {a.currency}"
    inputs = [line("account", f"{label} на {on.strftime('%d.%m.%Y')}", "plus", g.saved_minor, note=note, date=on,
                   to=ref("account", a.id, g.balance_as_of))]
    left = max(0, g.target_minor - g.saved_minor)
    pct = round(100 * g.saved_minor / g.target_minor) if g.target_minor else 0
    steps = [step("Цель", g.target_minor), step("Осталось накопить", left, expr=f"выполнено {pct}%")]
    notes = [f"Цель связана со счётом «{a.name}»: накоплено — это его остаток, взносы вручную не прибавляются.",
             f"Срок цели — {month_name(g.deadline)}, плановый взнос в месяц — {num(g.monthly_minor)} ₸."]
    return Trace(money(g.saved_minor), inputs=inputs, steps=steps, notes=notes, subject=g.name)


def goal_required(s: Snapshot, ref_id: str | None) -> Trace:
    """Reads the goal's outlook from Snapshot.goals (services/goals.outlook, SoT-013): nothing is computed here."""
    g = next((x for x in s.goals if str(x.id) == ref_id), None)
    if g is None:
        raise ApiError(404, "Цель не найдена")
    o = g.outlook
    if o.pace == "actual":
        pace = line("pace", f"Нынешний темп: средний приток за {o.actual_months} мес.", "info", o.pace_minor,
                    note="пополнения связанного счёта без процентов" if g.account is not None else "взносы в цель",
                    to=ref("goal", g.id))
    else:
        pace = line("pace", "Нынешний темп: плановый взнос", "info", o.pace_minor,
                    note="полного месяца истории пока нет", to=ref("goal", g.id))
    inputs = [line("target", "Цель", "plus", o.target_minor, to=ref("goal", g.id)),
              line("saved", "Накоплено", "minus", o.saved_minor, to=ref("goal", g.id),
                   note="как в «Накоплено на цель»"),
              line("deadline", "Срок", "info", unit="text", text=month_name(g.deadline)), pace]
    steps = [step("Осталось накопить", o.left_minor),
             step("Месяцев до срока", unit="months", text=str(o.months_left)),
             step("Нужно в месяц к сроку", o.required_minor,
                  expr=f"{num(o.left_minor)} ÷ {max(1, o.months_left)}, вверх до 1 000 ₸"),
             step("При нынешнем темпе — к", unit="text",
                  text=month_name(o.eta_month) if o.eta_month else "дата не определена: темп 0")]
    notes = ["Расчёт без доходности и без инфляции."]
    if o.pace == "actual" and o.planned_minor:
        notes.append(f"Ваш плановый взнос — {num(o.planned_minor)} ₸ в месяц; темп берётся из фактических пополнений.")
    return Trace(money(o.required_minor), inputs=inputs, steps=steps, notes=notes, subject=g.name)


def _months(x: float) -> str:
    return f"{x:.1f}".replace(".", ",").replace(",0", "")


def cushion_months(s: Snapshot, _: str | None) -> Trace:
    b = stress_svc.base_of(s)
    if b.missing:
        return Trace(None, "months", tuple(b.missing))
    cap = b.cfg["model"]["cushionCapMonths"]
    accounts = s.gap_pool_accounts
    e = s.essential
    inputs = [
        line("cash", "Деньги на счетах и наличные", "plus", b.cash_minor,
             [item(f"{a.bank} · {a.name}", s.available_kzt_minor(a), to=ref("account", a.id)) for a in accounts],
             note="только доступные деньги; замороженное и счета для целей не входят"),
        line("expenses", "Обязательные расходы в месяц", "info", b.expense_minor, [item(x["name"], x["amountMinor"], note=x.get("note")) for x in e.items]),
    ]
    items = b.plan().assets
    for a, it in zip(b.assets, items, strict=True):
        inputs.append(line(f"asset_{a.id}", f"Имущество: {a.name}", "plus", it.net_minor(),
                           note=f"деньги придут через {it.arrival_month - 1} мес.", to=ref("asset", a.id)))
    months_cash = stress_svc.cushion_of(b, cap)
    months = stress_svc.cushion_of(b, cap, assets=True)
    steps = [step("Только деньги", unit="months", text=_months(months_cash), expr=f"{num(b.cash_minor)} ÷ {num(b.expense_minor)}")]
    for it in sorted(items, key=lambda x: x.arrival_month):
        steps.append(step(f"Продажа «{next(a.name for a in b.assets if a.id == it.id)}» добавит деньги в месяце {it.arrival_month}",
                          it.net_minor(), expr="цена после скидки − комиссия − обременение"))
    steps.append(step("Месяцев, пока деньги не кончатся", unit="months", text=_months(months)))
    notes = ["Доход не учитывается: считаем худший случай, когда он пропал совсем."]
    if months >= cap:
        notes.append(f"Показан предел {cap} мес.: при таких расходах деньги практически не кончаются.")
    if b.cfg["status"] == "temporary":
        notes.append("Срок и скидка продажи имущества взяты из временных значений: справочник системных переменных ещё не подключён.")
    return Trace(round(months, 1), "months", inputs=inputs, steps=steps, notes=notes)


def asset_net(s: Snapshot, ref_id: str | None) -> Trace:
    a = next((x for x in stress_svc.assets_of(s) if str(x.id) == ref_id), None)
    if a is None:
        raise ApiError(404, "Имущество не найдено")
    cfg = stress_svc.config.load(s.db)
    it = stress_svc.sale_item(cfg, a)
    price = round(a.value_minor * (1 - it.discount_pct / 100))
    fee = round(price * it.commission_pct / 100)
    inputs = [
        line("value", "Ваша оценка", "plus", a.value_minor, date=a.valued_on, to=ref("asset", a.id)),
        line("discount", f"Скидка при продаже {it.discount_pct:g}%", "minus", a.value_minor - price, note="середина диапазона из справочника"),
        line("commission", f"Комиссия {it.commission_pct:g}%", "minus", fee),
        line("encumbrance", "Обременение", "minus", stress_svc.enc_minor(a), note="остаток долга под залог"),
    ]
    steps = [step("Цена продажи", price, expr="оценка × (1 − скидка)"), step("Остаётся в руках", it.net_minor(), expr="цена − комиссия − обременение")]
    notes = [f"Продажа займёт около {round(it.days)} дн.; деньги придут через {it.arrival_month - 1} мес."]
    if cfg["status"] == "temporary":
        notes.append("Скидка, комиссия и срок временные: справочник системных переменных ещё не подключён.")
    return Trace(money(it.net_minor()), inputs=inputs, steps=steps, notes=notes, subject=a.name)


def debt_months(s: Snapshot, ref_id: str | None) -> Trace:
    o = next((x for x in s.obligations if str(x.id) == ref_id and x.kind in stress_svc.LOAN_KINDS), None)
    if o is None:
        raise ApiError(404, "Долг не найден")
    items, _skipped = stress_svc.debt_list(s)
    d = next((x for x in items if x.id == str(o.id)), None)
    if d is None:
        return Trace(None, "months", ("debt_left",), subject=o.name)
    p = debts_eng.simulate([d], "minimum")
    inputs = [line("balance", "Остаток долга", "plus", d.balance_minor, note="оценка: платёж × месяцы до конца" if d.estimated else "введён вами",
                   to=ref("obligation", o.id)),
              line("payment", "Платёж в месяц", "minus", d.payment_minor, to=ref("obligation", o.id)),
              line("rate", "Ставка в год", "info", unit="text", text=f"{d.rate_pct:g}%" if d.rate_pct is not None else "не указана")]
    notes = [] if d.rate_pct is not None else ["Ставка не указана, проценты не считались: реальный срок может быть дольше."]
    if p.months is None:
        notes.append("Платёж не покрывает проценты: долг не закроется.")
    steps = [step("Месяцев до закрытия", unit="months", text="—" if p.months is None else str(p.months), expr="остаток растёт на проценты и уменьшается на платёж")]
    return Trace(p.months, "months", inputs=inputs, steps=steps, notes=notes, subject=o.name)


def gap_probability(s: Snapshot, _: str | None) -> Trace:
    b = stress_svc.base_of(s)
    if b.missing:
        return Trace(None, "percent", tuple(b.missing))
    m = b.cfg["model"]
    g = stress_svc.base_gap_of(b)
    inputs = [line("cash", "Деньги на счетах и наличные", "plus", b.cash_minor),
              line("expenses", "Обязательные расходы в месяц", "minus", b.expense_minor)]
    if b.income_low is not None:
        lo, hi = b.income_low, b.income_high if b.income_high is not None else b.income_low
        inputs.append(line("income_confirmed", "Подтверждённый доход в месяц", "plus", round((lo + hi) / 2),
                           note="в полном размере" + ("" if lo == hi else f", от {num(lo)} до {num(hi)} ₸"),
                           items=[item(i.name, pm.inc_minor(s.db, i), note=f"{i.day_of_month}-го числа", to=ref("income", i.id))
                                  for i in s.confirmed_incomes]))
    for p in b.expected:
        when = f"{p.day}-го числа каждого месяца" if p.monthly else f"{p.on.strftime('%d.%m.%Y')}"
        inputs.append(line(f"income_{p.status}_{p.name}", f"{p.name} ({income_model.STATUS_WORDS[p.status]})", "plus", round(p.expected * 100),
                           note=f"{when}; вероятность {round(p.prob * 100)}%, сумма {num(round(p.lo * 100))}–{num(round(p.hi * 100))} ₸. "
                                "В расчёт входит с дисконтом, пока вы не подтвердили выплату."))
    steps = [step("Месяцев в расчёте", unit="months", text=str(m["horizonMonths"])),
             step("Розыгрышей", unit="text", text=str(m["draws"]),
                  expr="в каждом доход случайно попадает в свой диапазон, а неподтверждённый приходит или нет по вероятности"),
             step("Вероятность, что деньги кончатся", unit="percent", text=f"{round(g['probability'] * 100)}%",
                  expr="доля розыгрышей, где деньги на счетах уходят ниже нуля")]
    notes = ["Неподтверждённый доход не отбрасывается, а учитывается с дисконтом: так вероятность не завышается и не занижается до подтверждения."]
    if b.income_low is None and not b.expected:
        notes.append("Доход не найден: считаем, что его нет. Добавьте выплату в «План → Платежи и доходы».")
    return Trace(round(g["probability"], 2), "percent", inputs=inputs, steps=steps, notes=notes)


BUILDERS = {"safe_daily": safe_daily, "account_balance": account_balance, "reserve_days": reserve_days, "goal_saved": goal_saved,
            "goal_required": goal_required, "cushion_months": cushion_months, "asset_net": asset_net, "debt_months": debt_months,
            "gap_probability": gap_probability}
