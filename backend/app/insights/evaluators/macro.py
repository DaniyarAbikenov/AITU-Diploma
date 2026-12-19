"""The base rate against inflation (K220 / A020): two official numbers and what they mean for the money lying on the
person's current accounts without interest. Only published facts are read; nothing is forecast and no product is
advised. Silent when either number is missing or too old (the reason is the same limit the forecast uses)."""
from datetime import timedelta

from app.insights.signals import Signal, not_ready, signal, tenge
from app.insights.snapshot import Snapshot

POSITIVE_PP = 1.5  # the rate is above inflation by at least this much: a fact worth saying
MIN_IDLE_MINOR = 100_000_00  # idle money below 100 000 ₸: the loss is too small to speak about
RATE_MAX_AGE_DAYS = 400  # a decision of the National Bank stays in force until the next one; older means a broken loader


def pp(v: float) -> str:
    return f"{v:+.2f}".replace(".", ",").replace("-", "−") + " п.п."


@signal("A020")
def a020(s: Snapshot) -> Signal:
    from app.engine.external import published
    from app.services import key_rate, macro_feed

    rate = key_rate.current(s.db, s.as_of)
    if rate is None or rate["stale"]:
        return not_ready("A020", "нет свежей базовой ставки")
    macro = macro_feed.load(s.db, s.as_of)
    if not macro.cpi:
        return not_ready("A020", "нет опубликованной инфляции")
    month = max(macro.cpi)
    infl = macro.cpi[month].get("cpi")
    age = (s.as_of - published(month)).days
    if infl is None or age > macro_feed.settings(s.db)["macro.cpi_max_age_days"]:
        return not_ready("A020", "инфляция опубликована давно")
    spread = key_rate.real_rate(rate["value"], infl)
    mode = "above" if spread >= POSITIVE_PP else "below" if spread < 0 else None
    idle = sum(s.available_kzt_minor(a) for a in s.usable_accounts if a.kind == "current" and a.currency == "KZT")
    base = Signal("A020", ready=True, triggered=False, evidence_valid=True, period=s.month, root_cause="rate_vs_inflation")
    if mode is None or idle < MIN_IDLE_MINOR:
        return base
    loss = round(idle * infl / 100)
    facts = (f"Базовая ставка НБ РК {rate['value']:g} % (с {rate['asOf']}), инфляция за {month:%m.%Y} {infl:g} % "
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
