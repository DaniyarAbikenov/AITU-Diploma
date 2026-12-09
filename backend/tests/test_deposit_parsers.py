from datetime import date

import pytest

from app.parsers.bcc import BccParser
from app.parsers.forte import ForteParser
from app.parsers.forte_deposit import ForteDepositParser
from app.parsers.registry import pick_parser
from tests import deposit_fixture as fx
from tests.conftest import API

pytestmark = pytest.mark.skipif(not fx.font_available(), reason="DejaVu font for the PDF fixture is not installed")


def test_forte_deposit_rows_reconcile_and_own_moves_are_internal():
    st = ForteDepositParser().parse(fx.forte_deposit_pdf())
    assert (st.bank, st.account_name, st.account_mask, st.currency) == ("ForteBank", "Forte Депозит *1234", "*1234", "KZT")
    assert [r.amount_minor for r in st.rows] == [-43_600, 5_000_000, 100_000]
    assert [r.merchant for r in st.rows] == [
        "Перевод на свой счёт *0007", "Пополнение со своего счёта *0007", f"Пополнение: {fx.OTHER}"]
    assert [r.internal for r in st.rows] == [True, True, False]
    assert {r.category for r in st.rows} == {"transfers"}
    assert (st.opening_balance_minor, st.closing_balance_minor, st.warnings) == (143_624, 5_200_024, [])
    assert (st.period_from, st.period_to) == (date(2026, 12, 1), date(2026, 12, 9))


def test_forte_deposit_mismatch_and_quiet_period():
    bad = ForteDepositParser().parse(fx.forte_deposit_pdf(totals="0,00 0,00 0,00 0,00 9,99 9,99"))
    assert any("не сходится" in w for w in bad.warnings)
    # a month without operations still brings the balance of the deposit
    quiet = ForteDepositParser().parse(fx.forte_deposit_pdf(rows=[], totals="1,00 0,00 0,00 0,00 1,00 1,00"))
    assert (quiet.rows, quiet.closing_balance_minor) == ([], 100)


def test_bcc_signs_from_the_running_balance():
    st = BccParser().parse(fx.bcc_pdf())
    assert (st.bank, st.account_name, st.account_mask, st.currency) == ("Bank CenterCredit", "BCC Депозит *5678", "*5678", "KZT")
    assert [r.amount_minor for r in st.rows] == [529_552, 1_000_000, -100_000]
    assert [r.merchant for r in st.rows] == ["Вознаграждение по депозиту", "Пополнение депозита", "Снятие с депозита"]
    assert [(r.internal, r.category) for r in st.rows] == [(False, "income"), (True, "transfers"), (True, "transfers")]
    assert (st.opening_balance_minor, st.closing_balance_minor, st.warnings) == (45_321_813, 46_751_365, [])
    assert (st.period_from, st.period_to) == (date(2026, 12, 1), date(2026, 12, 9))
    bad = BccParser().parse(fx.bcc_pdf(closing="1.00"))
    assert any("не сходится" in w for w in bad.warnings)


@pytest.mark.parametrize(("build", "parser"), [(fx.forte_deposit_pdf, ForteDepositParser), (fx.bcc_pdf, BccParser)])
def test_detected_from_the_file(build, parser):
    assert pick_parser(build(), "Kaspi Bank") is parser
    assert pick_parser(build(), "") is parser
    with pytest.raises(ValueError):
        parser().parse(b"not a pdf")


def test_forte_card_parser_does_not_take_a_deposit_statement():
    assert not ForteParser.detects("Выписка по сберегательному счету ForteBank")
    assert not ForteDepositParser.detects("Выписка по карточному счету Детализация выписки по ForteBank")


@pytest.mark.parametrize(("build", "count", "kind"), [(fx.forte_deposit_pdf, 3, "deposit"), (fx.bcc_pdf, 3, "deposit")])
def test_upload_twice_adds_nothing_and_makes_a_deposit(client, new_user, build, count, kind):
    def upload():
        r = client.post(f"{API}/imports", headers=new_user, data={"bank": ""},
                        files={"file": ("statement.pdf", build(), "application/pdf")})
        assert r.status_code < 300, r.text
        return r.json()["parsed"]

    assert (upload(), upload()) == (count, 0)
    accounts = client.get(f"{API}/accounts", headers=new_user).json()
    assert len(accounts) == 1 and accounts[0]["kind"] == kind
