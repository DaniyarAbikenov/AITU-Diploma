"""Kaspi Pay statements: rows, payment codes, reconciliation and the import of the KZT and USD accounts together."""
import asyncio
import uuid
from datetime import date

import pytest

from app.core.db import SessionLocal
from app.models import Account, Transaction, User
from app.parsers import sandbox
from app.parsers.kaspi_business import KaspiBusinessParser, build, classify, deal_key, join_rows
from app.parsers.registry import pick_parser
from app.services import imports
from tests import kaspi_business_fixture as fx
from tests.conftest import API

pytestmark = pytest.mark.skipif(fx.FONT is None, reason="no font for the PDF fixture")


def parse(currency="KZT", **kw):
    return KaspiBusinessParser().parse(fx.build_pdf(currency, **kw))


def _user(client):
    email = f"biz-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(f"{API}/auth/register", json={"email": email, "password": "secret-test-12", "name": "Тест"})
    return {"Authorization": f"Bearer {r.cookies['session']}"}, email


def _db_user(db, email):
    return db.query(User).filter(User.email == email).one()


def test_header_amounts_and_balances():
    st = parse()
    assert (st.bank, st.account_name, st.currency, st.account_mask) == ("Kaspi Bank", "Kaspi Pay KZT", "KZT", "*1111")
    assert (st.period_from, st.period_to) == (date(2026, 9, 1), date(2026, 9, 10))
    assert [r.amount_minor for r in st.rows[:4]] == [-195_000, -469_050, -1_000_000, 4_552_500]
    assert (st.opening_balance_minor, st.closing_balance_minor) == (0, 6_064_700)
    assert st.warnings == []


def test_usd_account_takes_its_currency_and_not_the_tenge_equivalent():
    st = parse("USD")
    assert {r.currency for r in st.rows} == {"USD"}
    assert (st.opening_balance_minor, st.closing_balance_minor) == (0, 132_040)
    assert st.warnings == []


def test_payment_codes():
    rows = {r.ref: r for r in parse().rows}
    assert rows["1001"].merchant == "Комиссия банка: ведение счёта Kaspi Pay" and not rows["1001"].internal
    assert rows["1002"].merchant == "ИП ТЕСТОВ" and rows["1002"].category is None
    assert rows["1003"].internal and rows["1004"].internal and rows["1009"].internal
    assert all(rows[n].merchant.startswith("Налоги и взносы: ") and not rows[n].internal for n in ("1006", "1007", "1008"))
    assert rows["1010"].merchant == "Поступление на счет: ТОО Клиент" and rows["1010"].category == "income"
    assert all(fx.IIN not in r.merchant and "KZ00" not in r.merchant for r in rows.values())
    assert classify("911", "ИПН за период", "", -1)["merchant"].startswith("Налоги и взносы")
    assert classify("190", "Отбасы банк. Пополнение депозита. Платежи на Kaspi.kz", "", -1)["internal"]
    assert "internal" not in classify("190", "Перевод собственных средств", "Чужой", 1)  # incoming: not own by the text alone


def test_deal_key_is_the_same_in_both_statements():
    a = deal_key("За проданные 10 USD по курсу 455.50 согласно заявке-обязательстве № 7 от 08/09/2026")
    b = deal_key("Продажа ин.валюты согласно заявке- обязательства № 7 от 08/09/2026 по курсу 455.5")
    assert a == b == "fx:7/08/09/2026@455.5"
    assert deal_key("За проданные 10 USD") is None


def test_row_cut_by_a_page_break_is_joined():
    a, b = fx.row("1", "01.09.2026 10:00:00", "5", "", "ТОО", "190", "Начало"), ["", "", "", "", "Тест", "", "", "", "конец"]
    joined = join_rows([[fx.HEAD, fx.NUMBERS, a], [fx.HEAD, fx.NUMBERS, b]])
    assert len(joined) == 1 and joined[0][4] == "ТОО Тест" and joined[0][8] == "Начало конец"


def test_mismatches_are_reported():
    assert any("не сходится" in w for w in parse(closing="1 000").warnings)
    rows = fx.KZT_ROWS[:-1]
    text = "Валюта счета: KZT\nВходящий остаток 0 KZT\nИсходящий остаток 1 KZT"
    st = build(text, [[*rows, ["Итого операций за период", None, "7", "3", "", None, None, None, None]]])
    assert any("Прочитано операций: 9, в итогах выписки: 10" in w for w in st.warnings)
    bad = fx.row("5", "01.09.2026 10:00:00", "", "90 000", "Банк", "213", fx.KZT_ROWS[3][8])
    assert any("курсом" in w for w in build(text, [[bad]]).warnings)
    broken = fx.row("6", "01.09.2026 10:00:00", "1x", "", "Банк", "190", "Тест")
    assert any("не удалось прочитать" in w for w in build(text, [[broken]]).warnings)


def test_detected_by_the_file_and_parsed_in_its_own_process():
    assert pick_parser(fx.build_pdf(), "Halyk Bank") is KaspiBusinessParser
    rows = [fx.row("1", "01.09.2026 10:00:00", "1", "", 'АО "Фридом Банк Казахстан"', "190", "Тест")]
    assert pick_parser(fx.build_pdf(rows=rows)) is KaspiBusinessParser  # another bank among the counterparties
    st = asyncio.run(sandbox.parse(fx.build_pdf("USD"), "kaspi"))
    assert st == parse("USD")
    with pytest.raises(ValueError):
        KaspiBusinessParser().parse(b"not a pdf")


@pytest.mark.parametrize("order", [("KZT", "USD"), ("USD", "KZT")])
def test_conversion_parts_are_linked_and_reimport_adds_nothing(client, order):
    _, email = _user(client)
    with SessionLocal() as db:
        u = _db_user(db, email)
        for cur in order:
            imports.import_statement(db, u, parse(cur), "pdf")
        accs = {a.currency: a for a in db.query(Account).filter(Account.user_id == u.id)}
        assert {c: a.balance_minor for c, a in accs.items()} == {"KZT": 6_064_700, "USD": 132_040}
        legs = db.query(Transaction).filter(Transaction.user_id == u.id, Transaction.deal_ref.is_not(None)).all()
        groups = {}
        for t in legs:
            groups.setdefault(t.transfer_group, []).append(abs(t.amount_minor))
        assert None not in groups and sorted(sorted(v) for v in groups.values()) == [[5_000, 2_276_250], [10_000, 4_552_500]]
        for cur in order:
            assert imports.import_statement(db, u, parse(cur), "pdf").parsed == 0


def test_dedup_is_by_document_date_and_amount(client):
    _, email = _user(client)
    with SessionLocal() as db:
        u = _db_user(db, email)
        imports.import_statement(db, u, parse(), "pdf")
        other = [*fx.KZT_ROWS[1:2], fx.row("1099", "09.09.2026 12:00:01", "4 690,50", "", "Банк", "190", "ИП ТЕСТОВ. Оплата с Kaspi QR")]
        other[0] = [*other[0][:8], "ИП ТЕСТОВ (уточнено). Оплата с Kaspi QR"]  # same document, other wording
        assert imports.import_statement(db, u, parse(rows=other), "pdf").parsed == 1  # only the new document


def test_accounts_in_different_currencies_do_not_merge_on_equal_last_digits(client, monkeypatch):
    _, email = _user(client)
    monkeypatch.setitem(fx.IBAN, "USD", "KZ00722S000000001111")
    with SessionLocal() as db:
        u = _db_user(db, email)
        a = imports.import_statement(db, u, parse("KZT"), "pdf").account_id
        b = imports.import_statement(db, u, parse("USD"), "pdf").account_id
        assert a != b and imports.match_account(db, u, parse("USD"))[0].id == b


def test_preview_shows_both_balances(client):
    h, _ = _user(client)
    r = client.post(f"{API}/imports/preview", headers=h, data={"bank": "Kaspi Bank"},
                    files={"file": ("s.pdf", fx.build_pdf("USD"), "application/pdf")})
    assert r.status_code == 200, r.text
    body = r.json()
    assert (body["currency"], body["operations"], body["openingBalance"], body["closingBalance"]) == ("USD", 3, 0, 1320.4)
    assert body["warnings"] == [] and client.get(f"{API}/accounts", headers=h).json() == []
