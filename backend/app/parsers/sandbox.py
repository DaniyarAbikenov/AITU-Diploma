import asyncio
import json
import os
import subprocess
import sys
from datetime import date
from pathlib import Path

from app.parsers.base import ParsedRow, ParsedStatement

TIMEOUT = 25  # seconds
PARALLEL = 2
ROOT = Path(__file__).parents[2]
_slots = asyncio.Semaphore(PARALLEL)


class ParseTimeout(Exception):
    pass


class Busy(Exception):
    pass


def _run(data: bytes, bank: str) -> dict:
    env = {"PATH": os.environ.get("PATH", ""), "PYTHONPATH": str(ROOT), "LANG": "C.UTF-8", "PYTHONIOENCODING": "utf-8"}
    try:
        p = subprocess.run([sys.executable, "-m", "app.parsers.worker", bank[:40]], input=data, capture_output=True,
                           timeout=TIMEOUT, cwd=ROOT, env=env)
    except subprocess.TimeoutExpired:
        raise ParseTimeout from None
    try:
        return json.loads(p.stdout)
    except ValueError:
        return {"error": "value", "message": "файл не удалось разобрать"}


def _statement(d: dict) -> ParsedStatement:
    day = lambda v: date.fromisoformat(v) if v else None  # noqa: E731
    rows = [ParsedRow(**{**r, "booked_on": day(r["booked_on"])}) for r in d["rows"]]
    return ParsedStatement(**{**d, "rows": rows, "period_from": day(d["period_from"]), "period_to": day(d["period_to"])})


async def parse(data: bytes, bank: str) -> ParsedStatement:
    """The server keeps answering while the file is parsed. Raises LookupError, NotImplementedError or ValueError."""
    if _slots.locked():
        raise Busy
    async with _slots:
        out = await asyncio.to_thread(_run, data, bank)
    if "ok" in out:
        return _statement(out["ok"])
    if out["error"] == "lookup":
        raise LookupError(out["message"])
    if out["error"] == "not_implemented":
        raise NotImplementedError
    raise ValueError(out["message"])
