"""Turns the parameters a person typed into effects of the stress engine. Nothing here knows an amount: the catalogue
says which parameters a scenario needs and how they become effects (see build.py), the person supplies the numbers."""
from dataclasses import dataclass

from app.scenario_catalog.schema import UNITS  # noqa: F401  (the units are documented there)

TO_MODEL = {"kzt": 1.0, "percent": 1.0, "months": 1.0}


class ParamError(ValueError):
    """The typed values do not fit the scenario; the message is for the person."""


def _value(p: dict, raw):
    if raw is None or raw == "":
        if p["required"]:
            raise ParamError(f"Заполните поле «{p['label_ru']}»")
        return None
    if isinstance(raw, bool) or not isinstance(raw, (int, float)) or raw != raw or abs(raw) == float("inf"):
        raise ParamError(f"«{p['label_ru']}»: нужно число")
    lo, hi = p.get("min"), p.get("max")
    if (lo is not None and raw < lo) or (hi is not None and raw > hi):
        raise ParamError(f"«{p['label_ru']}»: допустимо от {lo:g} до {hi:g}" if lo is not None and hi is not None
                         else f"«{p['label_ru']}»: значение вне допустимого диапазона")
    if p["unit"] == "months" and int(raw) != raw:
        raise ParamError(f"«{p['label_ru']}»: нужно целое число месяцев")
    return raw


def read_params(calc: dict, values: dict) -> dict:
    """Checked values by key; unknown keys are an error so that a typo does not silently become «no effect»."""
    keys = {p["key"] for p in calc["params"]}
    extra = set(values) - keys
    if extra:
        raise ParamError(f"Неизвестные параметры: {', '.join(sorted(extra))}")
    return {p["key"]: _value(p, values.get(p["key"])) for p in calc["params"]}


@dataclass
class Opts:
    """What the person chose besides the numbers: the currency of the amounts, an income source, an account."""
    currency: str = "KZT"
    rate: float = 1.0  # tenge per unit of `currency`
    income: dict | None = None  # {id, name, currency, monthly}: the source a salary scenario is about, monthly in tenge
    account: dict | None = None  # {id, name, currency, available}


def build_effects(calc: dict, values: dict, opts: Opts | None = None) -> list[dict]:
    """Effects in the shape app/stress/config.py reads (amount_min = amount_max: the amount is exactly what was typed).

    Amounts that are money are typed in `opts.currency` and leave in tenge at today's rate, marked with that currency so
    that a rate move of the same currency changes them. A salary scenario about one chosen income source changes
    that source only (a cut or a loss becomes minus a part of what the source brings a month)."""
    opts = opts or Opts()
    vals = read_params(calc, values)
    out = []
    for e in calc["effects"]:
        if "fixed" in e:
            share = float(e["fixed"])
            amount = share
        else:
            share = None
            amount = float(e["factor"]) * e["sign"]
            for k in e["params"]:
                amount *= vals[k] or 0.0  # an optional amount left empty makes the effect zero
        if amount == 0:
            continue  # a zero effect changes nothing (an optional amount left empty)
        delay = int(vals.get(e.get("delay_param")) or 0)
        months = vals.get(e.get("duration_param"))
        eff = {"target": e["target"], "change": e["change"], "label": e["label"], "period": e["period"]}
        if e.get("after_duration"):
            if not months:
                continue  # the money comes back after the term: no term, no return inside the calculation
            delay += int(months)
            months = None
        eff["start_delay_months"] = delay
        if e["target"] == "fx":
            if opts.currency == "KZT":
                raise ParamError("Выберите валюту: доллар, евро или рубль")
            eff.update(change="scale", currency=opts.currency)
            if e.get("pass_param") and vals.get(e["pass_param"]) is not None:
                eff["pass_through"] = vals[e["pass_param"]] / 100
        elif e["target"] == "income" and e["change"] in ("remove", "scale") and opts.income is not None:
            part = amount if e["change"] == "scale" else -amount  # a cut is a negative part of the source (amount = its share)
            amount = part * opts.income["monthly"]
            eff.update(change="add", currency=opts.income["currency"])
            if amount == 0:
                continue
        elif e["change"] == "add":
            amount *= opts.rate  # typed in the chosen currency, counted in tenge
            if opts.currency != "KZT":
                eff["currency"] = opts.currency
        eff["amount_min"] = eff["amount_max"] = amount
        if months and e["period"] == "month":
            eff["duration_months"] = int(months)
        out.append(eff)
    return out
