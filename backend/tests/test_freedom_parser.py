from datetime import date

import pytest

from app.parsers.freedom import FreedomParser
from tests import freedom_fixture as fx

pytestmark = pytest.mark.skipif(not fx.font_available(), reason="DejaVu font for the PDF fixture is not installed")


def test_parse_rows_and_reconcile():
    st = FreedomParser().parse(fx.build_pdf())
    assert st.bank == "Freedom Bank" and st.account_name == "Freedom Test Card"
    assert [r.amount_minor for r in st.rows] == [-234_000, -1_300_000, 40_000_000]
    assert st.rows[0].merchant == "Magnum Test"
    assert st.rows[2].merchant == "ТОО Работодатель Зарплата за август"
    assert st.warnings == []


def test_period_and_balance_come_from_the_header():
    st = FreedomParser().parse(fx.build_pdf())
    assert (st.period_from, st.period_to) == (date(2026, 8, 1), date(2026, 9, 4))  # not the first/last operation
    assert st.closing_balance_minor == 123_456


def test_warns_when_totals_do_not_match():
    bad = FreedomParser().parse(fx.build_pdf(summary=[("Покупка", "-1.00₸")]))
    assert any("не сходится" in w for w in bad.warnings)


def test_pending_conversions_and_cancellations_do_not_raise_a_false_warning():
    rows = [
        ("04.09.2026", "+605.00 ₸", "KZT", "Перевод", ["Перевод валюты Freedom на счет", "KZ00000Z000000000001"]),
        ("03.09.2026", "-610.00 ₸", "KZT", "", ["YANDEX.GO Test"]),
        ("02.09.2026", "+100.00 ₸", "KZT", "Покупка", ["Возврат. Отмена покупки"]),
        ("01.09.2026", "-900.00 ₸", "KZT", "Покупка", ["Magnum Test"]),
    ]
    summary = [("Перевод", "-605.00₸"), ("Покупка", "-1,000.00₸"), ("Сумма в обработке", "610.00₸")]
    st = FreedomParser().parse(fx.build_pdf(summary=summary, rows=rows))
    assert st.warnings == []
    assert [r.internal for r in st.rows] == [True, False, False, False]


def test_long_details_stay_with_their_own_row():
    long = [f"line {i}" for i in range(7)]
    rows = [("03.09.2026", "-1.00 ₸", "KZT", "Покупка", ["Short shop"]),
            ("02.09.2026", "-2.00 ₸", "KZT", "Перевод", long),
            ("01.09.2026", "-3.00 ₸", "KZT", "Покупка", ["Other shop"])]
    st = FreedomParser().parse(fx.build_pdf(summary=[("Покупка", "-6.00₸")], rows=rows))
    assert [r.merchant for r in st.rows] == ["Short shop", " ".join(long), "Other shop"]


def test_rejects_other_pdfs_and_garbage():
    with pytest.raises(ValueError):
        FreedomParser().parse(b"not a pdf")
