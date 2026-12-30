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
from dataclasses import dataclass, replace
from datetime import date, timedelta

import numpy as np
from sqlalchemy import select

from app.core.config import settings
from app.core.errors import ApiError
from app.core.money import to_major
from app.domain import forecast, spend_models
from app.domain import montecarlo as mc
from app.domain import safe_to_spend as sts_svc
from app.insights.snapshot import Snapshot
from app.models import GoalContribution, IncomeAllocation, Transaction
from app.services import accounts as acc_svc
from app.services import ledger, savings_start, spend_strategy, subcategories
from app.stress import service as stress_svc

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
    accounts = [a for a in s.usable_accounts if acc_svc.is_liquid(a, s.goal_account_ids)]
    liquid_items = [item(f"{a.bank} · {a.name}", s.available_kzt_minor(a), to=ref("account", a.id)) for a in accounts]

    held = [item("Свой неприкосновенный остаток", int(s.th.bufferMinor), to=ref("setting", "insights"))] if s.th.bufferMinor else []
    for r in s.db.scalars(select(IncomeAllocation).where(IncomeAllocation.user_id == s.user.id,
                                                         IncomeAllocation.status == "confirmed")):
        held += [item(x["name"], x["amountMinor"], note="часть дохода, отложенная вами",
                      to=ref("transaction", r.transaction_id)) for x in r.items]
    held += [item(name, v, note="часть зарплаты, распределённая вами") for name, v in s.split_held]
    end = st.until
    held += [item(f"Копилка «{f.name}»", f.still_this_month_minor,
                  note=f"отложено в этом месяце на платёж {f.due.strftime('%d.%m.%Y')}", to=ref("goal", f.goal_id))
             for f in s.sinking_funds if f.due > end and f.still_this_month_minor]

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

    if s.windfall_held_minor:
        held.append(item("Из разовой суммы, до вашего решения", s.windfall_held_minor, to=ref("transaction", s.windfall[0].id)))

    free = st.balance_minor
    inputs = [
        line("liquid", "Текущие счета и наличные", "plus", liquid, liquid_items, note="только доступные деньги"),
        line("held", "Отложено", "minus", s.limit_held_minor, held),
        line("payments", "Подтверждённые платежи в горизонте", "minus", st.committed_minor, payments),
    ]
    city_note = None
    if not s.needs and st.needs_minor and s.limit_needs.source == "minimum" and (here := s.limit_needs.city):
        diff = round((here.level - 1) * 100)
        where = "на уровне средних по стране" if diff == 0 else f"на {abs(diff)}% {'дороже' if diff > 0 else 'дешевле'} средних по стране"
        city_note = (f"Продукты в городе {here.city} {where} (stat.gov.kz, {here.items} товаров, "
                     f"{here.as_of.strftime('%m.%Y')}). "
                     + ("Прожиточный минимум умножен на это отношение." if s.limit_needs.city_applied
                        else "Прожиточный минимум взят общий по стране, поправка на город выключена."))
    if not s.needs and st.needs_minor:
        src = s.limit_needs
        needs.append(item("Еда, транспорт и связь" if src.source == "history" else "Прожиточный минимум", st.needs_minor,
                          note=(f"в среднем за {_plural_days(src.days)} с данными, " if src.source == "history"
                                else "повседневные траты вы не указали, а истории трат мало, ")
                          + f"{num(st.needs_daily_minor)} ₸ в день"))
    if needs:
        inputs.append(line("needs", "Повседневные траты", "minus", st.needs_minor, needs))
    if any(st.incoming):
        inputs.append(line("planned_income", "Плановый доход", "plus", sum(st.incoming),
                           [item("Плановый доход", v, d) for d, v in sorted(s.planned_income.items()) if d < st.until],
                           note="тратить его можно со дня после прихода"))
    inputs.append(line("horizon", "Горизонт", "info", unit="text",
                       text=f"{_plural_days(st.days)}, до {st.until.strftime('%d.%m.%Y')} включительно",
                       note=("до дня перед ближайшим подтверждённым доходом" if st.horizon == "income"
                             else f"подтверждённых доходов впереди нет, считаем на {_plural_days(st.days)}")))

    steps = [step("Свободные деньги", free, expr="счета − отложено")]
    tight = sts_svc.tightest_day(free, st.net)
    notes = ["Сумма предварительная: платежи и повседневные траты вычтены заранее, а любая трата вне плана её уменьшит."]
    if tight is not None:
        i, left = tight
        steps.append(step(f"Самый тесный день — {(s.as_of + timedelta(days=i)).strftime('%d.%m')}, "
                          f"день {i + 1} из {st.days}", left, expr="свободные деньги − платежи и повседневные траты до этого дня"
                          + (" + плановый доход до него" if any(st.incoming) else "")))
        steps.append(step("Делим на число дней до него", max(0, left) // (i + 1), expr=f"{num(left)} ÷ {i + 1}"))
    steps.append(step("Округляем вниз до целого тенге — это сумма на день", st.safe_daily_minor))
    notes.append({"normal": f"Вместе с повседневными тратами на день приходится {num(st.limit_daily_minor)} ₸.",
                  "needs": f"Режим «Только повседневные траты»: на них хватает, {num(st.limit_daily_minor)} ₸ в день.",
                  "survival": "Денег не хватает даже на повседневные траты: вместо суммы на день показываем, на сколько дней их хватит."}[st.mode])
    if st.deficit_minor:
        notes.append(f"Денег не хватает на {num(st.deficit_minor)} ₸: платежи и повседневные траты больше свободных денег"
                     + (f", первый день дефицита — {st.first_deficit_day.strftime('%d.%m')}." if st.first_deficit_day else "."))
    if city_note:
        notes.append(city_note)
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
    manual = list(s.db.scalars(select(Transaction).where(
        Transaction.account_id == a.id, Transaction.source == "manual", Transaction.voided.is_(False),
        acc_svc.manual_after(s.db, a, date.fromisoformat(since)))))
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
    accounts = s.reserve_accounts
    e = s.essential
    notes = [{"manual": "Обязательные расходы заданы вручную.", "fallback": "Автоматический расчёт неполный, взято введённое значение."}
             .get(e.source, "Обязательные расходы посчитаны автоматически из платежей, плановых платежей и повседневных трат.")]
    inputs = [
        line("savings", "Накопления (доступная часть)", "plus", sav,
             [item(f"{a.bank} · {a.name}", s.available_kzt_minor(a), to=ref("account", a.id)) for a in accounts],
             note="замороженные депозиты и деньги целей не входят"),
        *([line("earmarked", "Отложено под платежи", "minus", s.earmarked_savings_minor,
                [item(e.name, e.amount_minor) for e in s.earmarks],
                note="деньги уже назначены на конкретный платёж")] if s.earmarked_savings_minor else []),
        line("essential", "Обязательные расходы месяца", "info", ess,
             [item(x["name"], x["amountMinor"], note=x.get("note")) for x in e.items]),
    ]
    days = s.reserve_days()
    sav -= s.earmarked_savings_minor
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
        inputs.append(line("contributions", "Отложено", "plus", sum(c.applied_minor for c in rows), [
            item(c.note or ("Перевод между своими счетами" if c.transaction_id else "Записано «по слову»"), c.applied_minor, c.on,
                 note=None if c.transaction_id else "без перевода, по вашему слову",
                 to=ref("transaction", c.transaction_id, c.on.isoformat()) if c.transaction_id else None) for c in rows]))
    left = max(0, g.target_minor - g.saved_minor)
    pct = round(100 * g.saved_minor / g.target_minor) if g.target_minor else 0
    steps = [step("Цель", g.target_minor), step("Осталось накопить", left, expr=f"выполнено {pct}%")]
    notes = [f"Срок цели — {month_name(g.deadline)}, по плану откладывать в месяц {num(g.monthly_minor)} ₸."]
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
    notes = [f"Цель связана со счётом «{a.name}»: накоплено — это его остаток, отложенное вручную не прибавляется.",
             f"Срок цели — {month_name(g.deadline)}, по плану откладывать в месяц {num(g.monthly_minor)} ₸."]
    return Trace(money(g.saved_minor), inputs=inputs, steps=steps, notes=notes, subject=g.name)


def goal_required(s: Snapshot, ref_id: str | None) -> Trace:
    """Reads the goal's outlook from Snapshot.goals (services/goals.outlook, SoT-013): nothing is computed here."""
    g = next((x for x in s.goals if str(x.id) == ref_id), None)
    if g is None:
        raise ApiError(404, "Цель не найдена")
    o = g.outlook
    if o.pace == "actual":
        pace = line("pace", f"Нынешний темп: средний приток за {o.actual_months} мес.", "info", o.pace_minor,
                    note="пополнения связанного счёта без процентов" if g.account is not None else "отложено на цель",
                    to=ref("goal", g.id))
    else:
        pace = line("pace", "Нынешний темп: сколько планируете откладывать", "info", o.pace_minor,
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
        notes.append(f"Вы планируете откладывать {num(o.planned_minor)} ₸ в месяц; темп берётся из фактических пополнений.")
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
             note="только доступные деньги; замороженное и счета, привязанные к целям, не входят"),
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


SUB_SOURCES = {"data": "по данным", "answers": "по вашим ответам", "typical": "типично, без ваших ответов"}


def subcategory_breakdown(s: Snapshot, ref_id: str | None) -> Trace:
    """Reads services/subcategories.breakdown, the same figures as the category window."""
    if ref_id is None:
        raise ApiError(422, "Не указана категория")
    b = subcategories.breakdown(s.db, s.user, ref_id)
    inputs = [line(x["sub_id"], x["label"], "info", x["amount_minor"],
                   note=f"{SUB_SOURCES[x['source']]}; операций с известным местом: {x['fact_ops']}") for x in b["lines"]]
    steps = [step("Расходы категории в месяц", b["monthly_minor"],
                  expr=f"среднее за {b['months']} мес., операций {b['ops']}")]
    notes: list[str] = []
    if b["unknown_ops"]:
        notes.append(f"Операций без известного места: {b['unknown_ops']}, они разделены по вероятности.")
    return Trace(money(b["monthly_minor"]), inputs=inputs, steps=steps, notes=notes)


def savings_potential(s: Snapshot, _: str | None) -> Trace:
    """The lines of services/savings_start.overview, the same figures as the screen."""
    data = savings_start.overview(s)
    if data["potential"] is None:
        return Trace(None, "money", ("operations",))
    def note(x: dict) -> str:
        out = f"в месяц {num(round(x['monthly'] * 100))}"
        if x["basis"] == "calm":
            out += f", в спокойный месяц {num(round(x['calm'] * 100))}"
            if x["visits"]:
                out += f", это примерно на {x['visits']} посещ. меньше"
        elif x["basis"] == "share":
            out += f", {round(data['cutShare'] * 100)}% (мало истории)"
        return out

    inputs = [line(str(i), x["name"], "plus", round(x["part"] * 100), note=note(x))
              for i, x in enumerate(data["potentialLines"])]
    calm = any(x["basis"] == "calm" for x in data["potentialLines"])
    text = (f"По тратам за {data['months']} мес. Из мест берётся разница между обычным месяцем и вашим спокойным: "
            "уровень, ниже которого траты в этом месте опускались в четверти месяцев. Подписки целиком. "
            if calm else
            f"По тратам за {data['months']} мес. Истории мало для спокойного месяца, из мест берётся "
            f"{round(data['cutShare'] * 100)}%, подписки целиком. ")
    return Trace(money(round(data["potential"] * 100)), inputs=inputs, notes=[text + "Сумма округлена до тысячи."])


def forecast_macro(s: Snapshot, _: str | None) -> Trace:
    """What the official facts change in the balance forecast: the median balance in 60 days with them and without,
    on the same random numbers (so the difference is the factors, not the draw)."""
    ctx = ledger.build_context(s.db, s.user, s.as_of)
    used = ctx.macro_used
    seed = forecast.seed_for(s.user.id, ctx)
    days = 60
    with_factors = float(np.median(mc.simulate(ctx, days, settings.mc_paths, seed)[:, -1]))
    bare = replace(ctx, macro=None, spend_model=spend_models.DEFAULT, index_payments=0.0, index_income=0.0)
    without = float(np.median(mc.simulate(bare, days, settings.mc_paths, seed)[:, -1]))
    inputs, notes = [], []
    if used.cpi_month:
        on = (used.enabled and used.cpi_used) or used.index_rate is not None
        inputs.append(line("cpi", "Инфляция, год к году (stat.gov.kz)", "info", unit="text",
                           text=f"{used.cpi}% за {used.cpi_month.strftime('%m.%Y')}", date=used.cpi_published,
                           note="учтена" if on else "не учитывается"))
    if used.fx_date:
        inputs.append(line("fx", "Курс доллара (НБ РК)", "info", unit="text", text=f"{used.fx} ₸", date=used.fx_date,
                           note="учтён" if used.enabled and used.fx_used else "не учитывается"))
    if used.index_rate is not None:
        what = [w for w, on in (("платежи (кроме кредитов)", ctx.index_payments), ("доходы", ctx.index_income)) if on]
        inputs.append(line("index", "Индексация плана", "info", unit="text",
                           text=f"{' и '.join(what)}: +{used.index_rate}% в год"))
    if not used.enabled:
        notes.append("Учёт инфляции и курса в повседневных тратах выключен: замер не показал, что прогноз от этого точнее.")
    if used.enabled and ctx.planned_daily is not None:
        notes.append("Траты взяты из указанных вами повседневных трат, поэтому инфляция и курс их не меняют.")
    notes += [r[0].upper() + r[1:] + "." for r in used.reasons] if used.enabled else []
    notes.append(f"Число — разница медианы остатка через {days} дней с этими факторами и без них. Это не прогноз цен и курса.")
    return Trace(money(round((with_factors - without) * 100)), inputs=inputs, notes=notes)


def _pace(sid: str):
    def build(s: Snapshot, _: str | None) -> Trace:
        """Reads services/spend_strategy.compute, the same paces as the screen (SoT-015)."""
        out = spend_strategy.compute(s)
        if out is None:
            return Trace(None, missing=("accounts",))
        p = out.get(sid)
        if p.daily_minor is None:
            return Trace(None, missing=("operations",))
        inputs = []
        if sid == "max":
            inputs = [line("limit", "Сумма на день после повседневных трат", "info", out.limit_minor),
                      line("goals", "Отложено на цели за срок", "minus", out.goal_reserve_minor),
                      line("needs", "Повседневные траты в день (входят в темп)", "info", out.needs_per_day_minor)]
        else:
            inputs = [line("days", "Дней, которые покрывают выписки", "info", unit="text",
                           text=f"{out.history_days} из {out.window_days}")]
        notes = [f"Срок расчёта: {_plural_days(out.days)}, до {out.until.strftime('%d.%m.%Y')}."]
        if p.capped:
            notes.append("Привычный темп выше, чем позволяют деньги, поэтому он срезан до допустимого.")
        if out.low_data and sid != "max":
            notes.append(f"Мало данных: покрыто {out.history_days} дней, нужно хотя бы {out.enough_days}.")
        if p.source == "stated":
            notes.append("Истории трат нет, взяты повседневные траты.")
        if p.set_aside_minor is not None:
            notes.append(f"При таком темпе предлагаем отложить {num(p.set_aside_minor)} ₸ (35 дней, самый трудный день).")
        if p.goal is not None and p.goal.months_earlier:
            notes.append(f"Цель «{p.goal.goal.name}» будет достигнута на {p.goal.months_earlier} мес. раньше планового срока.")
        return Trace(money(p.daily_minor), inputs=inputs, notes=notes)
    return build


BUILDERS = {"spend_pace_max": _pace("max"), "spend_pace_normal": _pace("normal"), "spend_pace_save": _pace("save"), "forecast_macro": forecast_macro, "savings_potential": savings_potential, "subcategory_breakdown": subcategory_breakdown, "safe_daily": safe_daily, "account_balance": account_balance, "reserve_days": reserve_days, "goal_saved": goal_saved,
            "goal_required": goal_required, "cushion_months": cushion_months, "asset_net": asset_net}
