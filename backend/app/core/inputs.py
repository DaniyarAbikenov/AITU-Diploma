"""Strict parsing of ids, dates and months that come as text."""
import re
from datetime import date
from typing import Annotated

from pydantic import AfterValidator, Field

MAX_MONEY = 1e12


def parse_id(value: str | None) -> int | None:
    """A database id, or None for anything else (so the caller answers 'not found')."""
    return int(value) if value and re.fullmatch(r"[0-9]{1,18}", value) else None


def _real_date(v: str) -> str:
    try:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", v) or not 1970 <= date.fromisoformat(v).year <= 2200:
            raise ValueError
    except ValueError:
        raise ValueError("дата в формате ГГГГ-ММ-ДД") from None
    return v


def _real_month(v: str) -> str:
    if not re.fullmatch(r"(19[7-9][0-9]|2[01][0-9]{2})-(0[1-9]|1[0-2])", v):
        raise ValueError("месяц в формате ГГГГ-ММ")
    return v


IsoDate = Annotated[str, AfterValidator(_real_date)]
Month = Annotated[str, AfterValidator(_real_month)]
PathId = Annotated[int, Field(ge=1, le=2**53)]
