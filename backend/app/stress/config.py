"""Reference values of the stress module: how liquid each kind of property is and the catalogue of scenarios.

Where the values come from. The administrator's directory of system variables is the intended source (scenarios are
loaded by the admin as JSON). It does not exist yet, so `defaults.json` stands in for it. Every number there is a
placeholder marked «временно» and is returned to the client together with `status: "temporary"`; no number lives in code.
When the directory appears, only `load()` changes: it must return the same shape.

Shape of a scenario: {id, title, description, effects: [effect]}.
Effect: {target: income | expense | asset | debt, change: add | remove | scale, label, amount_min, amount_max, period: once | month,
duration_months?, start_delay_months, asset_type?}. Amounts: `add` is tenge (per month or once), `remove` is the share of the
target that disappears (0..1), `scale` is a signed fraction of it (0.1 is +10%, -0.3 is -30%).
"""
import json
from functools import lru_cache
from pathlib import Path

TARGETS = ("income", "expense", "asset", "debt")
CHANGES = ("add", "remove", "scale")
PERIODS = ("once", "month")
_FILE = Path(__file__).with_name("defaults.json")


@lru_cache(maxsize=1)
def _defaults() -> dict:
    return json.loads(_FILE.read_text(encoding="utf-8"))


def load() -> dict:
    """The active reference values. Today: the temporary defaults file."""
    cfg = json.loads(json.dumps(_defaults()))  # a copy: callers may not change the shared one
    cfg["source"] = "default"
    return cfg


def validate_scenario(sc: dict) -> None:
    """Raises ValueError for a scenario that the engine could not apply (used by tests and by the future admin upload)."""
    if not sc.get("id") or not sc.get("title") or not sc.get("effects"):
        raise ValueError("scenario needs id, title and at least one effect")
    for e in sc["effects"]:
        if e.get("target") not in TARGETS or e.get("change") not in CHANGES or e.get("period", "month") not in PERIODS:
            raise ValueError(f"bad effect in {sc['id']}: {e}")
        if e["target"] == "asset" and e["change"] == "add":
            raise ValueError(f"an asset effect can only scale or remove: {sc['id']}")
        if float(e["amount_min"]) > float(e["amount_max"]):
            raise ValueError(f"amount_min > amount_max in {sc['id']}")


def scenarios() -> list[dict]:
    out = load()["scenarios"]
    for sc in out:
        validate_scenario(sc)
    return out


def scenario(sc_id: str) -> dict | None:
    return next((s for s in scenarios() if s["id"] == sc_id), None)
