"""What official numbers mean for the person's own money: the base rate against inflation (K220 / A020), the exchange
rate and the payments in foreign currency (K221 / A021), inflation and an income that is not indexed (K222 / A022).
Only published facts are read; nothing is forecast and no product is advised. Silent when a number is missing or too
old."""
from datetime import timedelta

from app.insights.signals import Signal, not_ready, signal, tenge
from app.insights.snapshot import Snapshot

POSITIVE_PP = 1.5  # the rate is above inflation by at least this much: a fact worth saying
MIN_IDLE_MINOR = 100_000_00  # idle money below 100 000 ₸: the loss is too small to speak about
FX_DAYS = 30  # the change of the exchange rate is measured over these days
FX_MIN_CHANGE = 5.0  # %: a smaller move is everyday noise
FX_MAX_GAP_DAYS = 10  # the rate of "30 days ago" must be published near that day, or the change is not of 30 days
HIGH_INFLATION = 8.0  # % y/y: from here an income that stays the same is worth a card


def num(v: float) -> str:
    return f"{v:g}".replace(".", ",")


def pp(v: float) -> str:
    return f"{v:+.2f}".replace(".", ",").replace("-", "−") + " п.п."


@signal("A020")
def a020(s: Snapshot) -> Signal:
    from app.services import key_rate

    rate = key_rate.current(s.db, s.as_of)
    if rate is None or rate["stale"]:
        return not_ready("A020", "нет свежей базовой ставки")
    got = _inflation(s)
    if got is None:
        return not_ready("A020", "нет свежей инфляции")
    month, infl = got
    spread = key_rate.real_rate(rate["value"], infl)
    mode = "above" if spread >= POSITIVE_PP else "below" if spread < 0 else None
    idle = sum(s.available_kzt_minor(a) for a in s.usable_accounts if a.kind == "current" and a.currency == "KZT")
    base = Signal("A020", ready=True, triggered=False, evidence_valid=True, period=s.month, root_cause="rate_vs_inflation")
    if mode is None or idle < MIN_IDLE_MINOR:
        return base
    loss = round(idle * infl / 100)
    facts = (f"Базовая ставка НБ РК {num(rate['value'])} % (с {rate['asOf']}), инфляция за {month:%m.%Y} {num(infl)} % "
             f"к году назад: разница {pp(spread)}.")
    if mode == "above":
        text = (f"{facts} Деньги на текущих счетах ({tenge(idle)}) без процентов за год теряют в покупательной "
                f"способности около {tenge(loss)}.")
    else:
        text = (f"{facts} Ставка ниже инфляции: процентный доход по ставке НБ не покрывает рост цен. "
                f"Деньги на текущих счетах ({tenge(idle)}) за год теряют в покупательной способности около {tenge(loss)}.")
    return Signal("A020", ready=True, triggered=True, evidence_valid=True,
                  values={"mode": mode, "rate": rate["value"], "inflation": infl, "spreadPp": spread,
                          "idleMinor": idle}, evidence_ids=["macro:rate", "macro:cpi"], summary=text,
                  entity="macro:rate", period=s.month, root_cause="rate_vs_inflation", effort=0.0, urgency=0.05)


def _inflation(s: Snapshot):
    """(month of the data, headline % y/y) of the latest published and not too old inflation, or None."""
    from app.domain.external import published
    from app.services import macro_feed

    macro = macro_feed.load(s.db, s.as_of)
    if not macro.cpi:
        return None
    month = max(macro.cpi)
    infl = macro.cpi[month].get("cpi")
    if infl is None or (s.as_of - published(month)).days > macro_feed.settings(s.db)["macro.cpi_max_age_days"]:
        return None
    return month, infl


@signal("A021")
def a021(s: Snapshot) -> Signal:
    """change = latest official rate / rate 30 days ago - 1, per currency of the monthly payments;
    delta = monthly payments in that currency * (rate now - rate then). The currency with the largest |delta|."""
    from app.services import fx

    foreign: dict[str, int] = {}
    for o in s.obligations:
        if o.confirmed and o.currency != "KZT" and (o.ends_at is None or o.ends_at >= s.month):
            foreign[o.currency] = foreign.get(o.currency, 0) + o.amount_minor_in(s.month)
    if not foreign:
        return not_ready("A021", "нет платежей в валюте")
    best = None
    known = False
    for currency, minor in foreign.items():
        got = fx.change_since(s.db, currency, s.as_of - timedelta(days=FX_DAYS), FX_MAX_GAP_DAYS)
        if got is None:
            continue
        then, now = got
        known = True
        change = (now.rate / then - 1) * 100
        delta = round(minor * (now.rate - then))
        if abs(change) >= FX_MIN_CHANGE and delta and (best is None or abs(delta) > abs(best[0])):
            best = (delta, currency, change, then, now)
    if not known:
        return not_ready("A021", "нет свежего курса и курса месяц назад")
    if best is None:
        return Signal("A021", ready=True, triggered=False, evidence_valid=True, period=s.month, root_cause="fx_payments")
    delta, currency, change, then, now = best
    text = (f"Курс НБ РК {currency}: {num(then)} ₸ месяц назад, {num(now.rate)} ₸ на {now.rate_date:%d.%m.%Y} "
            f"({'+' if change > 0 else '−'}{num(round(abs(change), 1))} %). Ваши платежи в этой валюте стали в тенге "
            f"{'дороже' if delta > 0 else 'дешевле'} примерно на {tenge(abs(delta))} в месяц.")
    return Signal("A021", ready=True, triggered=True, evidence_valid=True,
                  values={"currency": currency, "direction": "up" if delta > 0 else "down", "deltaMinor": delta},
                  evidence_ids=[f"fx:{currency}"], summary=text, entity=f"fx:{currency}", period=s.month,
                  root_cause="fx_payments", effort=0.0, urgency=0.1)


@signal("A022")
def a022(s: Snapshot) -> Signal:
    """Tenge income stays the same while prices grow: its purchasing power after a year = income / (1 + cpi/100).
    Silent when the person already indexes incomes in the plan."""
    from app.services import plan_money as pm

    income = sum(pm.inc_minor(s.db, i, s.month) for i in s.confirmed_incomes if i.currency == "KZT")
    if income <= 0:
        return not_ready("A022", "нет подтверждённого дохода в тенге")
    got = _inflation(s)
    if got is None:
        return not_ready("A022", "нет свежей инфляции")
    month, infl = got
    if s.user.index_income or infl < HIGH_INFLATION:
        return Signal("A022", ready=True, triggered=False, evidence_valid=True, period=s.month,
                      root_cause="income_inflation")
    loss = round(income - income / (1 + infl / 100))
    text = (f"Инфляция за {month:%m.%Y} {num(infl)} % к году назад. Если доход {tenge(income)} в месяц не изменится, "
            f"через год на него можно будет купить примерно на {tenge(loss)} в месяц меньше нынешнего. "
            f"В прогнозе доход сейчас не индексируется.")
    return Signal("A022", ready=True, triggered=True, evidence_valid=True,
                  values={"inflation": infl, "incomeMinor": income, "lossMinor": loss},
                  evidence_ids=["macro:cpi"], summary=text, entity="macro:cpi", period=s.month,
                  root_cause="income_inflation", effort=0.0, urgency=0.05)


DEPOSIT_KINDS = ("deposit", "savings")
RATE_CUT_PP = 0.5  # the base rate fell by this much or more over RATE_CUT_MONTHS: a fact worth saying
RATE_CUT_MONTHS = 6


@signal("A023")
def a023(s: Snapshot) -> Signal:
    """A deposit or savings account in tenge with a rate the person typed that is lower than the latest published
    inflation. Silent without the rate, with a small balance or without fresh inflation."""
    got = _inflation(s)
    if got is None:
        return not_ready("A023", "нет свежей инфляции")
    month, infl = got
    found = []
    for a in s.usable_accounts:
        if a.kind in DEPOSIT_KINDS and a.currency == "KZT" and a.interest_rate is not None:
            minor = s.account_views[a.id].currentBalance
            minor = round((minor or 0) * 100)
            if minor >= MIN_IDLE_MINOR and a.interest_rate < infl:
                found.append((minor, a))
    base = Signal("A023", ready=True, triggered=False, evidence_valid=True, period=s.month, root_cause="deposit_vs_inflation")
    if not found:
        return base
    minor, a = max(found, key=lambda x: x[0])
    gap = round(a.interest_rate - infl, 2)
    text = (f"Ставка по счёту «{a.name}» {num(a.interest_rate)} % годовых, инфляция за {month:%m.%Y} {num(infl)} % к году "
            f"назад: разница {pp(gap)}. Деньги на счёте ({tenge(minor)}) растут в номинале медленнее цен. "
            f"Ставку вы указали сами, условия вклада могли измениться.")
    return Signal("A023", ready=True, triggered=True, evidence_valid=True,
                  values={"rate": a.interest_rate, "inflation": infl, "spreadPp": gap, "balanceMinor": minor},
                  evidence_ids=[f"account:{a.id}", "macro:cpi"], summary=text, entity=f"account:{a.id}",
                  period=s.month, root_cause="deposit_vs_inflation", effort=0.0, urgency=0.05)


@signal("A024")
def a024(s: Snapshot) -> Signal:
    """The base rate fell by RATE_CUT_PP or more over RATE_CUT_MONTHS, and a credit of the person has a typed rate above
    the current base rate. The loan with the highest rate speaks. Only the official decisions; nothing is forecast."""
    from app.domain.months import add_months
    from app.services import key_rate

    cur = key_rate.current(s.db, s.as_of)
    if cur is None or cur["stale"]:
        return not_ready("A024", "нет свежей базовой ставки")
    before = key_rate.in_force(key_rate.stored(s.db), add_months(s.as_of, -RATE_CUT_MONTHS))
    if before is None:
        return not_ready("A024", "нет решения по ставке полгода назад")
    cut = round(before.rate - cur["value"], 2)
    loans = [o for o in s.obligations if o.confirmed and o.kind in ("credit", "installment")
             and (o.ends_at is None or o.ends_at >= s.month) and o.interest_rate is not None
             and o.interest_rate > cur["value"]]
    base = Signal("A024", ready=True, triggered=False, evidence_valid=True, period=s.month, root_cause="loan_vs_base_rate")
    if cut < RATE_CUT_PP or not loans:
        return base
    o = max(loans, key=lambda x: x.interest_rate)
    text = (f"Базовая ставка НБ РК снизилась с {num(before.rate)} % ({before.on:%d.%m.%Y}) до {num(cur['value'])} % "
            f"({cur['asOf']}). У кредита «{o.name}» ставка {num(o.interest_rate)} % годовых, вы указали её сами. "
            f"Если у договора есть пересмотр ставки, можно уточнить условия в банке.")
    return Signal("A024", ready=True, triggered=True, evidence_valid=True,
                  values={"before": before.rate, "now": cur["value"], "cutPp": cut, "loanRate": o.interest_rate},
                  evidence_ids=["macro:rate", f"obligation:{o.id}"], summary=text, entity=f"obligation:{o.id}",
                  period=s.month, root_cause="loan_vs_base_rate", effort=0.0, urgency=0.05)
