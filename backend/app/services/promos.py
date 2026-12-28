"""Store promotions for a goal, from a hand-read register (data/promos.json: the store's own promotions page, the
promotion's dates, the date it was read).

A promotion is shown only for a goal whose name names the promotion's category, and only while today is inside its
dates: an entry without an end date is not in the file, and an expired one is never returned. Nothing is guessed."""
import json
from datetime import date
from functools import cache
from pathlib import Path

PATH = Path(__file__).resolve().parent.parent / "data" / "promos.json"

# the words of a goal's name that put it in a category
WORDS: dict[str, tuple[str, ...]] = {
    "laptop": ("ноутбук", "laptop", "macbook"),
    "smartphone": ("смартфон", "телефон", "iphone", "айфон", "galaxy"),
    "tv": ("телевизор", "телек", " tv"),
    "washer": ("стиральн", "сушильн"),
}


@cache
def register() -> dict:
    return json.loads(PATH.read_text(encoding="utf-8"))


def categories(goal_name: str) -> set[str]:
    low = " " + goal_name.lower().replace("ё", "е")
    return {c for c, ws in WORDS.items() if any(w in low for w in ws)}


def for_goal(goal_name: str, today: date) -> list[dict]:
    """Active promotions for a goal; the store-wide ones ("any") only when the goal matched some category."""
    cats = categories(goal_name)
    if not cats:
        return []
    out = []
    for p in register()["offers"]:
        if p["category"] not in cats and p["category"] != "any":
            continue
        if date.fromisoformat(p["validFrom"]) <= today <= date.fromisoformat(p["validTo"]):
            out.append({k: p[k] for k in ("id", "store", "title", "text", "validTo", "url", "pageIs", "checkedOn")})
    return sorted(out, key=lambda x: x["validTo"])
