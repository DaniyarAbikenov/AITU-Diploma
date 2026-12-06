"""Turns the parameters a person typed into effects of the stress engine. Nothing here knows an amount: the catalogue
says which parameters a scenario needs and how they become effects (see build.py), the person supplies the numbers."""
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


def build_effects(calc: dict, values: dict) -> list[dict]:
    """Effects in the shape app/stress/config.py reads (amount_min = amount_max: the amount is exactly what was typed)."""
    vals = read_params(calc, values)
    out = []
    for e in calc["effects"]:
        if "fixed" in e:
            amount = float(e["fixed"])
        else:
            amount = float(e["factor"]) * e["sign"]
            for k in e["params"]:
                amount *= vals[k] or 0.0  # an optional amount left empty makes the effect zero
        if amount == 0:
            continue  # a zero effect changes nothing (an optional amount left empty)
        eff = {"target": e["target"], "change": e["change"], "label": e["label"], "amount_min": amount, "amount_max": amount,
               "period": e["period"], "start_delay_months": int(vals.get(e.get("delay_param")) or 0)}
        months = vals.get(e.get("duration_param"))
        if months and e["period"] == "month":
            eff["duration_months"] = int(months)
        out.append(eff)
    return out
