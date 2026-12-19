"""What the limit says (layer 3 of research/safe-limit/spec-v2.md): one message with one next step.

The words are in limit_messages.json, in the order of importance (what lowered the figure comes before what only comments on it): the first message whose tag is set, whose mode is the
current one and whose every {figure} is known is shown. A figure comes from `facts`; nothing here changes the limit and no
model writes the text. No legal advice, no products, no judgement (tests/test_limit_messages.py keeps the list)."""
import json
import re
from functools import lru_cache
from pathlib import Path

from app.services.assistant import day, money

PATH = Path(__file__).with_name("limit_messages.json")
FIELD = re.compile(r"\{(\w+)\}")
MODES = ("normal", "needs", "survival")


@lru_cache(maxsize=1)
def catalog() -> dict:
    return json.loads(PATH.read_text(encoding="utf-8"))


def fields(m: dict) -> set[str]:
    return set(FIELD.findall(m["title"] + m["text"]))


def days(n: int) -> str:
    """«11 дней», the number of days after «на»."""
    if n % 10 == 1 and n % 100 != 11:
        return f"{n} день"
    return f"{n} дня" if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else f"{n} дней"


def _tenge(minor: int) -> str:
    return money(minor / 100)


def _percent(share: float) -> str:
    return f"{round(share * 100)}%"


def words(s, found: dict) -> dict[str, str]:
    """Every figure a message can name, as text. A figure that is not known is absent."""
    st = s.sts
    out = {"until": day(st.until), "days": days(st.days), "limit": _tenge(st.limit_daily_minor),
           "free": _tenge(st.safe_daily_minor), "needs": _tenge(st.limit_daily_minor), "deficit": _tenge(st.deficit_minor),
           "liquid": _tenge(s.liquid_minor)}
    if st.first_deficit_day:
        out["deficit_on"] = day(st.first_deficit_day)
    if st.runway_days:
        out["runway"] = days(st.runway_days)
    kinds = {"minor": _tenge, "share": _percent, "on": day, "rate": lambda v: f"{v:g}%".replace(".", ","), "text": str}
    return out | {k: kinds[kind](v) for k, (kind, v) in found.items()}


def pick(tags: list[str], mode: str, known: dict[str, str]) -> dict | None:
    for m in catalog()["messages"]:
        if mode in m["modes"] and (m["tag"] is None or m["tag"] in tags) and fields(m) <= known.keys():
            fill = lambda t: FIELD.sub(lambda x: known[x[1]], t)  # noqa: B023, E731
            return {"id": m["id"], "tag": m["tag"], "title": fill(m["title"]), "text": fill(m["text"]),
                    "action": m["action"], "disclaimer": catalog()["disclaimer"] if m.get("disclaimer") else None}
    return None


def message(s, found: dict[str, dict]) -> dict | None:
    """found: the tags of services/limit_inputs.find with their figures."""
    if s.sts is None:
        return None
    return pick(list(found), s.sts.mode, words(s, {k: v for f in found.values() for k, v in f.items()}))
