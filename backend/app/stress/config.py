"""Reference values of the stress module: how liquid each kind of property is and the catalogue of scenarios.

Where the values come from, in this order:
  1. the administrator's system variables (`app/services/sysvars.py`): `liquidity.<realty|car|valuables|other>`
     = {daysToSellMin, daysToSellMax, discountPctMin, discountPctMax, commissionPct, label?}, `stress.model` and
     `stress.options` (see defaults.json for the fields);
  2. the scenario reference the admin uploads as JSON (`ScenarioEntry`, kinds `shock` and `macro` with effects);
  3. `defaults.json`: every number there is a placeholder marked «временно». It is used for whatever the admin has not set,
     and the answer lists what was taken from it (`defaultsUsed`); `status` is "temporary" while that list is not empty.
No number lives in code.

Shape of a scenario: {id, title, description, effects: [effect]}.
Effect: {target: income | expense | asset | debt | fx, change: add | remove | scale, label, amount_min, amount_max,
period: once | month, duration_months?, start_delay_months, asset_type?, currency?}.
`currency` (default KZT) is the currency an `add` amount is paid in: it is in tenge at today's rate and moves with an `fx`
effect of that currency. `fx` (change `scale`, `currency` USD, EUR or RUB) moves the rate of the currency by the fraction
`amount` (0.1 = +10%): what the person holds, earns and owes in it is worth more or less tenge by their net position
(app/services/fx_position.py); `pass_through` (0..1) is the share of everyday spending in tenge that follows the rate. Amounts: `add` is tenge (per month or once),
`remove` is the share of the target that disappears (0..1), `scale` is a signed fraction of it (0.1 is +10%, -0.3 is -30%).
A reference record may also say `daily`, `weekly`, `monthly` or `yearly`; an `add` amount is converted to a month.
"""
import json
from copy import deepcopy
from functools import lru_cache
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ScenarioEntry
from app.services import sysvars

TARGETS = ("income", "expense", "asset", "debt", "fx")
CHANGES = ("add", "remove", "scale")
PERIODS = ("once", "month")
_FILE = Path(__file__).with_name("defaults.json")


LIQ_FIELDS = ("daysToSellMin", "daysToSellMax", "discountPctMin", "discountPctMax", "commissionPct")
STRESS_KINDS = ("shock", "macro")
TO_MONTH = {"once": ("once", 1.0), "monthly": ("month", 1.0), "month": ("month", 1.0), "daily": ("month", 30.0),
            "weekly": ("month", 52 / 12), "yearly": ("month", 1 / 12)}


@lru_cache(maxsize=1)
def _defaults() -> dict:
    return json.loads(_FILE.read_text(encoding="utf-8"))


def _num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v


def _merge_numbers(base: dict, over) -> dict | None:
    """The admin's dict over the default one; None when it is not usable (a missing or non-numeric field)."""
    if not isinstance(over, dict):
        return None
    out = {**base, **{k: v for k, v in over.items() if k == "label" or _num(v)}}
    ok = all(_num(out.get(f)) for f in LIQ_FIELDS if f in base) and out["daysToSellMin"] <= out["daysToSellMax"] \
        and out["discountPctMin"] <= out["discountPctMax"]
    return out if ok else None


def _convert_effect(e: dict) -> dict:
    period, k = TO_MONTH.get(e.get("period", "month"), ("month", 1.0))
    out = {kk: e[kk] for kk in ("target", "change", "label", "duration_months", "start_delay_months", "asset_type", "currency",
                                 "pass_through") if kk in e}
    out["label"] = e.get("label") or ""
    out["period"] = period
    f = k if e["change"] == "add" and e.get("period") != "once" else 1.0
    out["amount_min"], out["amount_max"] = e["amount_min"] * f, e["amount_max"] * f
    out.setdefault("start_delay_months", 0)
    return out


def _entry_effects(rec: dict, by_id: dict, seen: tuple = ()) -> list[dict]:
    effects = [_convert_effect(e) for e in rec.get("effects", [])]
    for ref in rec.get("includes", []) if len(seen) < 3 else []:
        if ref in seen or ref == rec["id"] or ref not in by_id:
            continue
        effects += _entry_effects(by_id[ref], by_id, (*seen, rec["id"]))
    return effects


def _text(v) -> str:
    return " ".join(v) if isinstance(v, list) else v or ""


def _reference_scenarios(db: Session) -> tuple[list[dict], list[dict]]:
    """(scenarios, skipped) from the uploaded reference: active shocks and macro events that have effects."""
    rows = db.scalars(select(ScenarioEntry).where(ScenarioEntry.active.is_(True), ScenarioEntry.source != "catalog").order_by(ScenarioEntry.id)).all()
    by_id = {r.id: r.data for r in rows}
    out, skipped = [], []
    for r in rows:
        if r.kind not in STRESS_KINDS:
            continue
        try:
            effects = _entry_effects(r.data, by_id)
            if not effects:
                continue
            sc = {"id": r.id, "title": r.title_ru, "description": _text(r.data.get("risks_ru")), "effects": effects,
                  "needsVerification": _text(r.data.get("needs_verification_ru")), "probabilityHint": r.data.get("probability_hint"),
                  "version": r.version}
            validate_scenario(sc)
        except (ValueError, KeyError, TypeError) as err:
            skipped.append({"id": r.id, "reason": f"сценарий не применим к расчёту: {err}"})
            continue
        out.append(sc)
    return out, skipped


def load(db: Session | None = None) -> dict:
    """The active reference values (see the module text). Without a session: the temporary defaults only."""
    cfg = json.loads(json.dumps(_defaults()))  # a copy: callers may not change the shared one
    cfg["note"] = cfg.get("note", "")
    used: list[str] = []
    skipped: list[dict] = []
    for kind in list(cfg["liquidity"]):
        got = _merge_numbers(cfg["liquidity"][kind], sysvars.get(db, f"liquidity.{kind}")) if db is not None else None
        if got is None:
            used.append(f"liquidity.{kind}")
        else:
            cfg["liquidity"][kind] = got
    for key, base in (("model", cfg["model"]), ("options", cfg["options"])):
        over = sysvars.get(db, f"stress.{key}") if db is not None else None
        if isinstance(over, dict) and all(k in over for k in base) and all(
                _num(v) if not isinstance(v, dict) else all(_num(x) for x in v.values()) for v in over.values()):
            cfg[key] = deepcopy({**base, **over})
        else:
            used.append(f"stress.{key}")
    ref, skipped = _reference_scenarios(db) if db is not None else ([], [])
    if ref:
        cfg["scenarios"], cfg["source"] = ref, "reference"
    else:
        cfg["source"] = "default"
        used.append("scenarios")
    cfg["defaultsUsed"], cfg["skipped"] = used, skipped
    cfg["status"] = "temporary" if used else "reference"
    return cfg


def validate_scenario(sc: dict) -> None:
    """Raises ValueError for a scenario that the engine could not apply."""
    if not sc.get("id") or not sc.get("title") or not sc.get("effects"):
        raise ValueError("scenario needs id, title and at least one effect")
    for e in sc["effects"]:
        if e.get("target") not in TARGETS or e.get("change") not in CHANGES or e.get("period", "month") not in PERIODS:
            raise ValueError(f"bad effect in {sc['id']}: {e}")
        if e["target"] == "asset" and e["change"] == "add":
            raise ValueError(f"an asset effect can only scale or remove: {sc['id']}")
        if e["target"] == "fx" and (e["change"] != "scale" or e.get("currency", "USD") not in ("USD", "EUR", "RUB")):
            raise ValueError(f"an fx effect scales the rate of USD, EUR or RUB: {sc['id']}")
        if e.get("currency", "KZT") not in ("KZT", "USD", "EUR", "RUB"):
            raise ValueError(f"unknown currency in {sc['id']}")
        if float(e["amount_min"]) > float(e["amount_max"]):
            raise ValueError(f"amount_min > amount_max in {sc['id']}")


def scenarios(db: Session | None = None) -> list[dict]:
    out = load(db)["scenarios"]
    for sc in out:
        validate_scenario(sc)
    return out


def scenario(db: Session | None, sc_id: str) -> dict | None:
    return next((s for s in scenarios(db) if s["id"] == sc_id), None)
