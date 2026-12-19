"""Moving a parser must not change a single row, date, sum or warning (tests/golden/parsers.py)."""
import json

import pytest

from tests import kaspi_fixture
from tests.golden import parsers

pytestmark = pytest.mark.skipif(not kaspi_fixture.font_available(), reason="DejaVu font for the PDF fixture is not installed")


@pytest.fixture(scope="module")
def got() -> dict:
    return parsers.results()


@pytest.mark.parametrize("name", json.loads(parsers.FILE.read_text()) if parsers.FILE.exists() else [])
def test_parser_result_is_unchanged(got, name):
    assert got[name] == json.loads(parsers.FILE.read_text())[name]


def test_every_parser_has_a_golden_file(got):
    from app.parsers import registry

    known = {p.__name__ for p in registry.PARSERS.values()} | {"KaspiDebtParser", "ForteDepositParser"}
    assert {r["parser"] for r in got.values()} == known
    assert set(got) == set(json.loads(parsers.FILE.read_text()))
