"""The Kaspi debt certificate: parsing, the comparison with the user's loans and saving what was confirmed.
"Today" is 2026-10-20 (tests/conftest.py). The certificate is synthetic (tests/kaspi_debt_fixture.py)."""
from datetime import date

import pytest

from app.core.db import SessionLocal
from app.models import ImportBatch, Obligation, Transaction
from app.parsers.kaspi_debt import KaspiDebtParser, parse_text
from app.parsers.registry import pick_parser
from tests import kaspi_debt_fixture as fx
from tests import kaspi_fixture
from tests.conftest import API

font = pytest.mark.skipif(not kaspi_fixture.font_available(), reason="no font for the PDF fixtures")


def ok(r, code=200):
    assert r.status_code == code, r.text
    return r.json()


def test_contracts_are_read_without_personal_data():
    p = parse_text("\n".join(fx.LINES))
    assert p.issued_on == date(2026, 10, 18) and p.rows == [] and p.warnings == []
    buy, card, closed = p.contracts
    assert (buy.title, buy.debt_minor, buy.overdue_minor, buy.limit_minor) == \
        ("Кредит на Покупки от 14.03.2026", 21_428_150, 0, 30_000_000)
    assert (card.signed_on, card.debt_minor, card.overdue_minor) == (date(2025, 6, 2), 4_800_000, 120_000)
    assert (closed.closed, closed.debt_minor, closed.mask, closed.closed_on) == (True, 0, "*1234", date(2026, 9, 5))
    for secret in ("Тестов", "000000000000", "TEST-0000", "1990"):
        assert secret not in repr(p)


def test_sums_under_a_row_of_labels_and_a_long_date():
    p = parse_text("СПРАВКА о задолженности\n«7» октября 2026 г.\nКредит на Покупки от 14.03.2026\n"
                   "Лимит кредитования  Размер просроченной задолженности  Остаток долга\n"
                   "300 000,00 ₸  0,00 ₸  214 281,50 ₸\n")
    assert p.issued_on == date(2026, 10, 7)
    c, = p.contracts
    assert (c.limit_minor, c.overdue_minor, c.debt_minor) == (30_000_000, 0, 21_428_150)


def test_a_contract_without_its_debt_is_reported_not_guessed():
    p = parse_text("СПРАВКА о задолженности\nпо состоянию на 18.10.2026\n"
                   "Кредит на Покупки от 14.03.2026\nЛимит кредитования: 300 000,00 ₸\n"
                   "Карта для платежей от 02.06.2025\nОстаток долга: 10 000,00 ₸\n")
    assert [c.debt_minor for c in p.contracts] == [1_000_000] and p.warnings
    with pytest.raises(ValueError):
        parse_text("СПРАВКА о задолженности\nпо состоянию на 18.10.2026\n")


@font
def test_the_file_is_recognised_and_statements_are_not():
    assert pick_parser(fx.build_pdf()) is KaspiDebtParser
    assert pick_parser(kaspi_fixture.build_pdf()) is not KaspiDebtParser
    assert pick_parser(kaspi_fixture.build_pdf(certificate=True)) is not KaspiDebtParser


@font
def test_preview_writes_nothing_and_confirming_updates_the_loans(client, new_user):
    h = new_user
    ob = ok(client.post(f"{API}/obligations", headers=h, json={
        "name": "Телефон", "kind": "installment", "amount": 25_000, "dayOfMonth": 15,
        "debtLeft": 240_000, "debtLeftOn": "2026-09-01", "principal": 300_000}), 201)
    files = {"file": ("spravka.pdf", fx.build_pdf(), "application/pdf")}
    pre = ok(client.post(f"{API}/imports/preview", headers=h, files=files, data={"bank": ""}))
    cert = pre["certificate"]
    assert pre["operations"] == 0 and pre["accounts"] == [] and cert["issuedOn"] == "2026-10-18"
    buy, card, closed = cert["contracts"]
    assert (buy["loanId"], buy["matchedBy"], buy["debt"]) == (ob["id"], "limit", 214_281.5)
    assert card["loanId"] is None and closed["closed"]
    assert (cert["loans"][0]["debtLeft"], cert["loans"][0]["dayOfMonth"]) == (240_000, 15)
    assert "Тестов" not in str(pre) and "000000000000" not in str(pre)
    ok(client.post(f"{API}/imports", headers=h, files=files, data={"bank": ""}), 422)
    assert ok(client.get(f"{API}/loans", headers=h))["items"][0]["debtLeft"] == 240_000  # nothing written yet

    done = ok(client.post(f"{API}/loans/certificate", headers=h, json={"issuedOn": cert["issuedOn"], "items": [
        {"key": buy["key"], "action": "update", "loanId": ob["id"], "debt": buy["debt"], "overdue": 0},
        {"key": card["key"], "action": "create", "name": "Карта Kaspi", "kind": "credit", "payment": 8_000,
         "dayOfMonth": 2, "debt": card["debt"], "overdue": card["overdue"]}]}))
    assert done == {"updated": 1, "created": 1, "closed": 0}
    phone, new = ok(client.get(f"{API}/loans", headers=h))["items"]
    assert (phone["debtLeft"], phone["debtTypedOn"], phone["certificateOn"], phone["overdue"], phone["payment"]) == \
        (214_281.5, "2026-10-18", "2026-10-18", 0, 25_000)
    assert (new["name"], new["debtLeft"], new["overdue"], new["payment"]) == ("Карта Kaspi", 48_000, 1_200, 8_000)
    again = ok(client.post(f"{API}/imports/preview", headers=h, files=files, data={"bank": ""}))["certificate"]
    assert [c["matchedBy"] for c in again["contracts"][:2]] == ["contract", "contract"]

    with SessionLocal() as db:
        row = db.get(Obligation, int(ob["id"]))
        assert db.query(Transaction).filter_by(user_id=row.user_id).count() == 0
        assert db.query(ImportBatch).filter_by(user_id=row.user_id).count() == 0


def test_saving_checks_the_owner_and_the_fields(client, new_user):
    h = new_user
    ob = ok(client.post(f"{API}/obligations", headers=h, json={
        "name": "Кредит", "kind": "credit", "amount": 10_000, "dayOfMonth": 5}), 201)

    def send(*items, on="2026-10-18"):
        return client.post(f"{API}/loans/certificate", headers=h, json={"issuedOn": on, "items": list(items)})

    good = {"key": "a", "action": "update", "loanId": ob["id"], "debt": 5_000}
    ok(send({**good, "loanId": "999999"}), 404)
    ok(send(good, {**good, "key": "b"}), 422)
    ok(send(good, {"key": "b", "action": "create", "debt": 1}), 422)  # no payment: nothing is made up
    ok(send(good, on="2026-11-01"), 422)
    assert ok(client.get(f"{API}/loans", headers=h))["items"][0]["debtLeft"] is None  # all or nothing
    ok(send({**good, "debt": 0, "overdue": 0, "closedOn": "2026-09-05"}))
    loan, = ok(client.get(f"{API}/loans", headers=h))["items"]
    assert (loan["debtLeft"], loan["endsAt"]) == (0, "2026-09")


def test_a_loan_an_earlier_certificate_named_and_this_one_lacks_is_asked_about():
    from types import SimpleNamespace as NS

    from app.parsers.base import ParsedStatement
    from app.services import debt_certificate as dc

    def loan(i, ref, on=date(2026, 9, 18), ends=None):
        return NS(id=i, contract_ref=ref, certificate_on=on, ends_at=ends)

    parsed = ParsedStatement(bank="Kaspi Bank", account_name="c", rows=[], issued_on=date(2026, 10, 18))
    obs = [loan(1, "a"), loan(2, "b"), loan(3, None), loan(4, "d", on=date(2026, 10, 18)), loan(5, "e", ends="2026-08"),
           loan(6, "f")]
    got = dc.missing(obs, parsed, seen={"a"}, matched={6}, month="2026-10")
    # b: named before, not listed now. a: listed. 3: no certificate before. 4: confirmed the same day. 5: ended. 6: matched
    assert [o.id for o in got] == [2]


def test_the_person_confirms_a_loan_closed_and_the_app_does_not_close_it_itself(client, new_user):
    h = new_user
    ob = ok(client.post(f"{API}/obligations", headers=h, json={
        "name": "Пылесос", "kind": "installment", "amount": 9_000, "dayOfMonth": 12, "debtLeft": 18_000,
        "debtLeftOn": "2026-09-01"}), 201)
    assert ok(client.get(f"{API}/loans", headers=h))["items"][0]["endsAt"] is None
    ok(client.post(f"{API}/loans/certificate", headers=h, json={"issuedOn": "2026-10-18"}), 422)  # nothing to save
    done = ok(client.post(f"{API}/loans/certificate", headers=h, json={"issuedOn": "2026-10-18", "closedLoans": [ob["id"]]}))
    assert done == {"updated": 0, "created": 0, "closed": 1}
    got = next(x for x in ok(client.get(f"{API}/loans", headers=h))["items"] if x["id"] == ob["id"])
    assert got["endsAt"] == "2026-10" and got["debtLeft"] == 0


def test_the_person_closes_an_instalment_by_hand_and_takes_it_back(client, new_user):
    h = new_user
    ob = ok(client.post(f"{API}/obligations", headers=h, json={
        "name": "Телефон", "kind": "installment", "amount": 9_000, "dayOfMonth": 12, "debtLeft": 18_000,
        "debtLeftOn": "2026-09-01"}), 201)
    ok(client.post(f"{API}/loans/{ob['id']}/close", headers=h, json={"on": "2999-01-01"}), 422)  # not yet
    got = next(x for x in ok(client.post(f"{API}/loans/{ob['id']}/close", headers=h, json={})) ["items"]
               if x["id"] == ob["id"])
    assert got["debtLeft"] == 0 and got["endsAt"] is not None and got["next"] is None
    back = next(x for x in ok(client.post(f"{API}/loans/{ob['id']}/reopen", headers=h)) ["items"]
                if x["id"] == ob["id"])
    assert back["endsAt"] is None and back["debtLeft"] is None
