from datetime import date

import pytest

from app.parsers.eurasian import EurasianParser
from app.parsers.forte import ForteParser
from app.parsers.registry import pick_parser
from tests import forte_fixture as fx
from tests.conftest import API

pytestmark = pytest.mark.skipif(not fx.font_available(), reason="DejaVu font for the PDF fixture is not installed")


def test_forte_rows():
    st = ForteParser().parse(fx.forte_pdf())
    assert (st.bank, st.account_name, st.account_mask) == ("ForteBank", "Forte карта *0001", "*0001")
    assert [r.amount_minor for r in st.rows] == [-150_000, -1_200_000, 2_000_000, 6_100_000, -70_000, 84_450]
    assert [r.merchant for r in st.rows] == [
        "TEST SHOP", "Перевод между своими счетами *0002", "Снятие со своего вклада", "Входящий перевод P2P",
        "Перевод: Тестов Тест", "Возврат: YANDEX.EDA"]
    assert [r.internal for r in st.rows] == [False, True, True, False, False, False]
    assert st.rows[0].category == "food"  # from the MCC, cut between two lines
    assert st.closing_balance_minor == 123_456 and st.warnings == []
    assert (st.period_from, st.period_to) == (date(2026, 9, 1), date(2026, 9, 6))


def test_eurasian_rows_reconcile_with_balances():
    st = EurasianParser().parse(fx.eurasian_pdf())
    assert (st.bank, st.account_name, st.account_mask) == ("Eurasian Bank", "Eurasian карта *0003", "*0004")
    assert [r.amount_minor for r in st.rows] == [300_000, -265_810, 7_539]
    assert [r.merchant for r in st.rows] == ["Входящий перевод: С карты другого банка", "YANDEX.EDA", "Бонусы банка"]
    assert (st.opening_balance_minor, st.closing_balance_minor, st.warnings) == (202_400, 244_129, [])
    bad = EurasianParser().parse(fx.eurasian_pdf(closing="1.00"))
    assert any("не сходится" in w for w in bad.warnings)


@pytest.mark.parametrize(("build", "parser"), [(fx.forte_pdf, ForteParser), (fx.eurasian_pdf, EurasianParser)])
def test_detected_from_the_file_and_empty_or_foreign_files_rejected(build, parser):
    assert pick_parser(build(), "Kaspi Bank") is parser
    with pytest.raises(ValueError, match="ни одной операции"):
        parser().parse(build(rows=[]))
    with pytest.raises(ValueError):
        parser().parse(b"not a pdf")


@pytest.mark.parametrize(("build", "count"), [(fx.forte_pdf, 6), (fx.eurasian_pdf, 3)])
def test_upload_twice_adds_nothing(client, new_user, build, count):
    def upload():
        r = client.post(f"{API}/imports", headers=new_user, data={"bank": "Kaspi Bank"},
                        files={"file": ("statement.pdf", build(), "application/pdf")})
        assert r.status_code < 300, r.text
        return r.json()["parsed"]

    assert (upload(), upload()) == (count, 0)
    assert len(client.get(f"{API}/accounts", headers=new_user).json()) == 1
