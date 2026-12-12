from datetime import date

import pytest

from app.parsers.kaspi import KaspiParser, is_deposit_move
from tests import kaspi_fixture as fx

pytestmark = pytest.mark.skipif(not fx.font_available(), reason="DejaVu font for the PDF fixture is not installed")


def test_parse_rows_signs_and_internal_flags():
    st = KaspiParser().parse(fx.build_pdf())
    assert st.bank == "Kaspi Bank" and st.account_name == "Kaspi Gold"
    assert [r.amount_minor for r in st.rows] == [-234_000, 500_000, -1_375_620, -3_000_000, 40_000_000, -11_000]
    assert [r.internal for r in st.rows] == [False, True, False, False, False, False]
    assert st.rows[0].merchant == "Magnum Test"
    assert st.rows[2].merchant == "GOOGLE*TEST AB12CD (-30,00 USD)"
    assert st.rows[3].merchant == "Оплата Kaspi Кредита"  # a credit payment is a real expense, not an own-account move
    assert st.rows[4].merchant == "Пополнение: ТОО Работодатель"


def test_reconciles_with_balances_and_warns_otherwise():
    ok = KaspiParser().parse(fx.build_pdf())
    assert ok.warnings == [] and ok.closing_balance_minor == 45_879_380
    bad = KaspiParser().parse(fx.build_pdf(closing="458 000,00"))
    assert any("не сходится" in w for w in bad.warnings)


def test_statement_attached_to_a_balance_certificate():
    """The note "- Сумма заблокирована" under the table once replaced the column name "Сумма": the amount column
    shrank, no amount was read and the upload failed with "no operations". The card number of the statement header
    is the account number, not the IBAN of the certificate page."""
    st = KaspiParser().parse(fx.build_pdf(certificate=True))
    assert [r.amount_minor for r in st.rows] == [-234_000, 500_000, -1_375_620, -3_000_000, 40_000_000, -11_000]
    assert st.warnings == [] and st.closing_balance_minor == 45_879_380
    assert st.account_mask == "*1111"


def test_rejects_other_pdfs_and_garbage():
    with pytest.raises(ValueError):
        KaspiParser().parse(b"not a pdf")


def test_deposit_moves_are_between_own_accounts():
    assert is_deposit_move("Перевод", "Перевод на карту на kaspi.kz 59 000,00 ₸")
    assert is_deposit_move("Пополнение", "С Kaspi Gold через kaspi.kz 60 000,00 ₸")
    assert not is_deposit_move("Перевод", "Анна А.")
    assert not is_deposit_move("Пополнение", "В Kaspi Банкомате")


def test_deposit_statement_balance_name_and_clean_details():
    """A deposit statement prints "На Депозите <date>: <sum>" without a sign: the balance was not read, the account
    was named after "Kaspi Gold" from the details (a current account, not a deposit) and the running balance and the
    footer were glued to the descriptions."""
    st = KaspiParser().parse(fx.build_deposit_pdf())
    assert st.account_name == "Kaspi Депозит" and st.account_mask == "*4444"
    assert st.closing_balance_minor == 4_551_250 and st.warnings == []
    assert (st.period_from, st.period_to) == (date(2026, 9, 1), date(2026, 9, 4))
    assert [r.merchant for r in st.rows] == ["Пополнение: С Kaspi Gold через kaspi.kz", "Перевод: Перевод на карту на kaspi.kz",
                                             "Перевод: Перевод на карту на kaspi.kz", "Вознаграждение: Проценты по Kaspi Депозиту"]
    assert [r.internal for r in st.rows] == [True, True, True, False]  # interest is income
    bad = KaspiParser().parse(fx.build_deposit_pdf(closing="45 000,00"))
    assert any("не сходится" in w for w in bad.warnings)


def test_deposit_statement_without_the_bank_name_in_capitals_is_read():
    """A deposit opened from another deposit starts with "С Депозита ... через kaspi.kz" and has no footer: "Kaspi"
    is nowhere in it, so the bank was not found ("Не удалось определить банк") and the parser refused the file."""
    from app.parsers.registry import pick_parser

    data = fx.build_deposit_pdf(closing="18 512,50", rows=fx.DEPOSIT_FROM_DEPOSIT_ROWS, footer=False)
    assert pick_parser(data) is KaspiParser
    st = KaspiParser().parse(data)
    assert st.account_name == "Kaspi Депозит" and st.account_mask == "*4444"
    assert [r.amount_minor for r in st.rows] == [2_000_000, -150_000, 1_250]
    assert [r.internal for r in st.rows] == [True, True, False]
    assert st.closing_balance_minor == 1_851_250
    assert not KaspiParser.detects("Выписка по депозиту другого банка")
