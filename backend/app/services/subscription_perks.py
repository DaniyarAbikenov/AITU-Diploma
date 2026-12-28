"""Cheaper or free ways to keep a subscription, from a register read off the services' own pages
(data/subscription_perks.json: the page, the date it was read, the page's condition).

A perk is shown only when a repeating charge the person has not dismissed matches it by name. Nothing is guessed: the
register has no entry for a service whose page could not be read, and the condition is shown with the offer, never
assumed true (the app does not know whether the person studies)."""
import json
from functools import cache
from pathlib import Path

PATH = Path(__file__).resolve().parent.parent / "data" / "subscription_perks.json"


@cache
def register() -> dict:
    return json.loads(PATH.read_text(encoding="utf-8"))


def _norm(name: str) -> str:
    return name.lower().replace("ё", "е")


def for_charge(name: str) -> dict | None:
    """The perk whose service the charge's name contains, as the API shows it; None when nothing matches."""
    low = _norm(name)
    reg = register()
    for p in reg["perks"]:
        if any(m in low for m in p["match"]):
            return {"id": p["id"], "service": p["service"], "condition": p["condition"], "text": p["text"],
                    "url": p["url"], "pageIs": p["pageIs"], "checkedOn": p.get("checkedOn", reg["checkedOn"])}
    return None
