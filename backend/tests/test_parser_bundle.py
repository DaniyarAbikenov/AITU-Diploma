"""The Python that runs in the browser is the parsers' own files. This keeps the packed copy fresh, and checks that
what the browser entry gives is what the server's endpoint accepts and what the server's own parser reads."""
import subprocess
import sys
from pathlib import Path

import pytest

from app.parsers.device import read
from app.parsers.registry import pick_parser
from app.schemas import ParsedStatementIn
from tests import deposit_fixture as d
from tests import forte_fixture as f
from tests import freedom_fixture as fr
from tests import halyk_fixture as h
from tests import kaspi_business_fixture as kb
from tests import kaspi_debt_fixture as kd
from tests import kaspi_fixture as k
from tests import otbasy_fixture as o

ROOT = Path(__file__).resolve().parents[2]
CASES = {"forte_deposit": (d.forte_deposit_pdf, "Forte"), "bcc": (d.bcc_pdf, "BCC"), "forte": (f.forte_pdf, "Forte"),
         "eurasian": (f.eurasian_pdf, "Eurasian"), "freedom": (fr.build_pdf, "Freedom"), "halyk": (h.halyk_pdf, "Halyk"),
         "kaspi_business": (kb.build_pdf, "Kaspi"), "kaspi": (k.build_pdf, "Kaspi"),
         "kaspi_deposit": (k.build_deposit_pdf, "Kaspi"), "otbasy": (o.otbasy_pdf, "Otbasy")}


def test_the_packed_parsers_are_the_current_ones():
    run = subprocess.run([sys.executable, str(ROOT / "scripts" / "pack_parsers.py"), "--check"], capture_output=True, text=True)
    assert run.returncode == 0, run.stderr or run.stdout


@pytest.mark.parametrize("name", CASES)
def test_the_browser_entry_gives_what_the_server_reads_and_accepts(name):
    build, bank = CASES[name]
    data = build()
    got = read(data, bank)["ok"]
    want = pick_parser(data, bank)().parse(data)
    assert [(r["bookedOn"], r["amountMinor"], r["merchant"]) for r in got["rows"]] == [
        (r.booked_on.isoformat(), r.amount_minor, r.merchant) for r in want.rows]
    ParsedStatementIn.model_validate({**got, "rows": [{k_: v for k_, v in r.items() if k_ != "masked"} for r in got["rows"]]})


def test_a_certificate_and_a_broken_file_are_named_not_raised():
    assert read(kd.build_pdf(), "Kaspi")["error"]["code"] == "certificate"
    assert read(b"not a pdf", "Kaspi")["error"]["code"] in ("unreadable", "bank")
