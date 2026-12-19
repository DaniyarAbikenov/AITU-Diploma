import asyncio
import json
import logging
import os
import subprocess
import sys
from datetime import date
from pathlib import Path

from app.core.config import settings
from app.parsers.base import DebtContract, ParsedRow, ParsedStatement

log = logging.getLogger(__name__)
TIMEOUT = settings.parse_timeout  # seconds
PARALLEL = 2
ROOT = Path(__file__).parents[2]
_slots = asyncio.Semaphore(PARALLEL)


class ParseTimeout(Exception):
    pass


class Busy(Exception):
    pass


def _run(data: bytes, bank: str) -> dict:
    env = {"PATH": os.environ.get("PATH", ""), "PYTHONPATH": str(ROOT), "LANG": "C.UTF-8", "PYTHONIOENCODING": "utf-8",
           "PARSE_MEMORY_MB": str(settings.parse_memory_mb)}
    try:
        p = subprocess.run([sys.executable, "-m", "app.parsers.worker", bank[:40]], input=data, capture_output=True,
                           timeout=TIMEOUT, cwd=ROOT, env=env)
    except subprocess.TimeoutExpired:
        raise ParseTimeout from None
    try:
        return json.loads(p.stdout)
    except ValueError:
        log.error("statement parser process failed with exit code %s", p.returncode)  # nothing from the file
        if p.returncode < 0:  # killed by a signal: the host ran out of memory
            return {"error": "value", "message": "выписка слишком большая для разбора на этом сервере: загрузите её по частям (по месяцам)"}
        return {"error": "value", "message": "файл не удалось разобрать"}


def _statement(d: dict) -> ParsedStatement:
    day = lambda v: date.fromisoformat(v) if v else None  # noqa: E731
    rows = [ParsedRow(**{**r, "booked_on": day(r["booked_on"])}) for r in d["rows"]]
    contracts = [DebtContract(**{**c, "signed_on": day(c["signed_on"]), "closed_on": day(c["closed_on"])})
                 for c in d["contracts"]]
    return ParsedStatement(**{**d, "rows": rows, "contracts": contracts, "issued_on": day(d["issued_on"]),
                              "period_from": day(d["period_from"]), "period_to": day(d["period_to"])})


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
