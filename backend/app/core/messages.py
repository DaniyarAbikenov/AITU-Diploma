"""Translates a fixed Russian sentence of the API into the language of the request (core/lang.py).
Unknown sentences stay Russian: a missing translation is never an error."""
import re
from functools import lru_cache

from app.core import lang
from app.core.messages_bot import LINES
from app.core.messages_bot import PATTERNS as BOT_PATTERNS
from app.core.messages_errors import ERRORS, PATTERNS

_COMPILED = [(re.compile(rf"^{p}$", re.S), kk, en) for p, kk, en in PATTERNS]
_INDEX = {"kk": 0, "en": 1}


@lru_cache(maxsize=4096)
def _translate(text: str, to: str) -> str:
    if (row := ERRORS.get(text)) is not None:
        return row[_INDEX[to]]
    for rx, kk, en in _COMPILED:
        if m := rx.match(text):
            tpl = kk if to == "kk" else en
            return re.sub(r"\{(\d)\}", lambda g: m.group(int(g.group(1))), tpl)
    return text


def tr(text: str, to: str | None = None) -> str:
    to = to or lang.current()
    if to not in _INDEX or not text:
        return text
    return _translate(text, to)


_BOT = [(re.compile(rf"^{p}$", re.S), kk, en) for p, kk, en in BOT_PATTERNS]
_MARKS = ("✅ ", "⬜ ")


@lru_cache(maxsize=4096)
def _line(text: str, to: str) -> str:
    """One line of a bot message: the exact sentence, a sentence with a value in it, or a checkbox before a section name."""
    if (row := LINES.get(text)) is not None:
        return row[_INDEX[to]]
    for rx, kk, en in _BOT:
        if m := rx.match(text):
            tpl = kk if to == "kk" else en
            return re.sub(r"\{(\d)\}", lambda g: _line(m.group(int(g.group(1))), to), tpl)
    for mark in _MARKS:
        if text.startswith(mark):
            return mark + _line(text[len(mark):], to)
    return _translate(text, to)  # the sentences of the API (an error read out by the bot)


def tr_text(text: str, to: str | None = None) -> str:
    """A bot message or a button label in the language of the chat; line by line, unknown lines stay Russian."""
    to = to or lang.current()
    if to not in _INDEX or not text:
        return text
    return "\n".join(_line(line, to) for line in text.split("\n"))
