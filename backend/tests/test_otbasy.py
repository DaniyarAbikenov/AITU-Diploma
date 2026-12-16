"""Otbasy Bank deposit statements: the parser, and what the import proposes for a deposit that expects a top-up every
month (a deposit for goals, a goal «Квартира», the monthly top-up as a payment of the plan). Synthetic data only."""
import uuid
from datetime import date

import pytest

from app.parsers.otbasy import OtbasyParser
from app.parsers.registry import pick_parser
from app.services import regular_topup
from tests import otbasy_fixture as fx
from tests.conftest import API

needs_font = pytest.mark.skipif(not fx.font_available(), reason="DejaVu font for the PDF fixture is not installed")


@needs_font
def test_rows_balances_and_period():
    st = OtbasyParser().parse(fx.otbasy_pdf())
    assert (st.bank, st.account_name, st.account_mask, st.currency) == ("Otbasy Bank", "Отбасы Депозит *ABCD", "*ABCD", "KZT")
    assert (st.period_from, st.period_to) == (date(2026, 1, 1), date(2026, 5, 1))
    assert [(r.booked_on.isoformat(), r.amount_minor) for r in st.rows] == [
        ("2026-01-12", 2_000_000), ("2026-01-20", 500_050), ("2026-01-31", 120_010), ("2026-02-11", 1_800_000),
        ("2026-02-27", 3_000_000), ("2026-03-10", 2_200_000), ("2026-03-15", -400_000), ("2026-04-13", 300_000)]
    assert (st.opening_balance_minor, st.closing_balance_minor, st.warnings) == (10_000_000, 19_520_060, [])
    assert (st.account_kind, st.regular_topup) == ("savings", True)  # «накопительный»: out of the daily limit


@needs_font
def test_top_ups_are_own_money_interest_and_premium_are_income():
    rows = OtbasyParser().parse(fx.otbasy_pdf()).rows
    kinds = {(r.merchant, r.internal, r.category) for r in rows}
    assert kinds == {
        ('Пополнение депозита от АО "Kaspi bank"', True, "transfers"),
        ("Пополнение депозита от Народного банка", True, "transfers"),
        ("Вознаграждение по депозиту", False, "income"),
        ("Премия государства", False, "income"),
        ("Снятие с депозита", True, "transfers"),
    }


@needs_font
def test_interest_accrued_for_the_year_is_a_note_not_operations():
    st = OtbasyParser().parse(fx.otbasy_pdf())
    assert not any("Начисление" in r.merchant for r in st.rows) and len(st.rows) == 8
    assert any("211,00 ₸" in n and "в конце года" in n for n in st.notes)
    assert any("12 345,67" in n for n in st.notes)
    # without the section there is nothing to note about accrued interest
    assert not any("в конце года" in n for n in OtbasyParser().parse(fx.otbasy_pdf(accrued=[])).notes)


@needs_font
def test_totals_that_do_not_match_give_a_warning():
    assert any("не сходятся" in w for w in OtbasyParser().parse(fx.otbasy_pdf(closing="1,00")).warnings)
    st = OtbasyParser().parse(fx.otbasy_pdf(page2=fx.PAGE2[:-1]))  # an operation lost: rows ≠ total in − total out
    assert any("Сумма операций не сходится" in w for w in st.warnings)


@needs_font
def test_detected_before_kaspi_whose_name_is_in_the_top_ups():
    data = fx.otbasy_pdf()
    assert pick_parser(data, "") is OtbasyParser
    assert pick_parser(data, "Kaspi Bank") is OtbasyParser
    with pytest.raises(ValueError):
        OtbasyParser().parse(b"not a pdf")


def test_other_banks_naming_otbasy_in_their_operations_are_not_taken():
    # a Halyk card statement paying into these deposits names the bank, not its БИК or site
    halyk = "АО «Народный Банк Казахстана» Выписка Отбасы банк. Пополнение депозита"
    assert not OtbasyParser.detects(halyk)
    assert not OtbasyParser.detects("Kaspi Gold Перевод в Отбасы банк БИК: HCSKKZKA")
    assert OtbasyParser.detects("Выписка по депозиту c 01.01.2026г. БИК: HCSKKZKA")


def test_estimate_of_the_monthly_top_up():
    steady = [(date(2026, m, 5), 10_000_00) for m in (1, 2, 3)]
    assert regular_topup.estimate(steady) == (10_000_00, 5, False)
    # varying amounts, two top-ups in one month, a month skipped: the median of the months, «уточните сумму»
    varying = [(date(2026, 1, 12), 20_000_00), (date(2026, 1, 20), 5_000_00), (date(2026, 2, 11), 18_000_00),
               (date(2026, 4, 13), 3_000_00)]
    assert regular_topup.estimate(varying) == (18_000_00, 12, True)  # months: 25 000, 18 000, 3 000
    assert regular_topup.estimate([]) is None
    # only the last year counts
    old = [(date(2024, 1, 1), 99_000_00)] + steady
    assert regular_topup.estimate(old) == (10_000_00, 5, False)


def _user(client):
    r = client.post(f"{API}/auth/register", json={"email": f"ot-{uuid.uuid4().hex[:8]}@example.com",
                                                  "password": "secret-test-12", "name": "Т"})
    return {"Authorization": f"Bearer {r.cookies['session']}"}


def _upload(client, h, data=None):
    r = client.post(f"{API}/imports", headers=h, data={"bank": ""},
                    files={"file": ("otbasy.pdf", data or fx.otbasy_pdf(), "application/pdf")})
    assert r.status_code == 201, r.text
    return r.json()


@needs_font
def test_import_makes_a_savings_deposit_and_proposes_a_goal_and_the_top_up(client):
    h = _user(client)
    report = _upload(client, h)
    assert report["parsed"] == 8 and report["warnings"] == [] and any("в конце года" in n for n in report["notes"])
    [acc] = client.get(f"{API}/accounts", headers=h).json()
    assert (acc["kind"], acc["confirmed"]) == ("savings", True) and "forGoals" not in acc
    assert acc["balance"] == 195_200.6
    assert report["goalProposal"] == {"accountId": acc["id"], "accountName": acc["name"], "name": "Квартира",
                                      "goalId": None, "goalName": None}
    topup = report["topupPayment"]
    assert (topup["amount"], topup["dayOfMonth"], topup["estimated"]) == (22_000, 12, True)
    [ob] = client.get(f"{API}/obligations", headers=h).json()
    assert (ob["id"], ob["kind"], ob["accountId"], ob["detected"], ob["confirmed"], ob["amountEstimated"]) == (
        topup["id"], "savings", acc["id"], True, False, True)
    # the top-ups of the deposit pay the month; the withdrawal does not count
    assert ob["paidByMonth"]["2026-03"] == 22_000 and ob["leftByMonth"]["2026-03"] == 0
    assert ob["paidByMonth"]["2026-04"] == 3_000

    # the same statement again: no copies of the operations and no second payment
    again = _upload(client, h)
    assert again["parsed"] == 0 and len(client.get(f"{API}/obligations", headers=h).json()) == 1

    # the user checks the amount and confirms: the proposal is decided, no hint any more
    r = client.patch(f"{API}/obligations/{ob['id']}", headers=h, json={"amount": 20_000, "confirmed": True})
    assert r.status_code == 200 and r.json()["amountEstimated"] is False and r.json()["confirmed"] is True
    assert _upload(client, h)["topupPayment"] is None

    # a goal for the deposit: once it is tied to the account, nothing is proposed any more
    r = client.post(f"{API}/goals", headers=h, json={"name": "Квартира", "target": 5_000_000, "deadline": "2030-01",
                                                      "accountId": acc["id"]})
    assert r.status_code == 201, r.text
    assert _upload(client, h)["goalProposal"] is None


@needs_font
def test_an_existing_housing_goal_is_proposed_for_linking(client):
    h = _user(client)
    client.post(f"{API}/goals", headers=h, json={"name": "Своя квартира", "target": 9_000_000, "deadline": "2031-01"})
    goal = client.get(f"{API}/goals", headers=h).json()[0]
    p = _upload(client, h)["goalProposal"]
    assert (p["goalId"], p["goalName"]) == (goal["id"], "Своя квартира")


@needs_font
def test_a_rejected_top_up_is_not_proposed_again(client):
    h = _user(client)
    ob = _upload(client, h)["topupPayment"]
    client.patch(f"{API}/obligations/{ob['id']}", headers=h, json={"rejected": True})
    assert _upload(client, h)["topupPayment"] is None
    assert len(client.get(f"{API}/obligations", headers=h).json()) == 1


@needs_font
def test_top_ups_are_spending_of_a_savings_account_but_not_income_or_debt(client):
    h = _user(client)
    card = client.post(f"{API}/accounts", headers=h, json={"bank": "Kaspi Bank", "name": "Kaspi Gold", "kind": "current",
                                                           "balance": 500_000}).json()
    # the card's side of the March top-up: once both statements are in, it is a move between own accounts
    r = client.post(f"{API}/transactions", headers=h, json={"accountId": card["id"], "date": "2026-03-10",
                                                            "amount": -22_000, "merchant": "Перевод в Отбасы банк",
                                                            "category": "transfers"})
    assert r.status_code == 201, r.text
    _upload(client, h)
    card_tx = next(t for t in client.get(f"{API}/transactions", headers=h).json() if t["merchant"] == "Перевод в Отбасы банк")
    assert card_tx["internal"] is True
    # Otbasy is «накопительный», and money put into savings is spent: it is no longer at hand
    assert card_tx["categoryId"] == "savings"
    march = client.get(f"{API}/transactions/totals", headers=h, params={"date_from": "2026-03-01", "date_to": "2026-03-31"}).json()
    assert (march["income"], march["expense"]) == (0, 22_000)
    feb = client.get(f"{API}/transactions/totals", headers=h, params={"date_from": "2026-02-01", "date_to": "2026-02-28"}).json()
    assert feb["income"] == 30_000  # the state premium is income; the top-up is not
    ob = _upload(client, h)["topupPayment"]
    client.patch(f"{API}/obligations/{ob['id']}", headers=h, json={"confirmed": True})
    points = client.get(f"{API}/obligations/dti-history", headers=h).json()
    assert points and all(p["debt"] == 0 and p["payments"] == 0 for p in points)  # a savings payment is not a debt

    # the way out, if the person wants it kept apart from spending: the account is made a deposit
    deposit = next(a for a in client.get(f"{API}/accounts", headers=h).json() if a["bank"] == "Otbasy Bank")
    assert client.patch(f"{API}/accounts/{deposit['id']}", headers=h, json={"kind": "deposit"}).status_code == 200
    march = client.get(f"{API}/transactions/totals", headers=h, params={"date_from": "2026-03-01", "date_to": "2026-03-31"}).json()
    assert (march["income"], march["expense"]) == (0, 0)


def _card(email: str):
    from sqlalchemy import select

    from app.core.db import SessionLocal
    from app.insights.signals import REGISTRY
    from app.insights.snapshot import Snapshot
    from app.models import User

    with SessionLocal() as db:
        return REGISTRY["A005"](Snapshot(db, db.scalar(select(User).where(User.email == email))))


@needs_font
def test_monthly_reminder_until_the_deposit_is_topped_up(client):
    email = f"ot-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(f"{API}/auth/register", json={"email": email, "password": "secret-test-12", "name": "Т"})
    h = {"Authorization": f"Bearer {r.cookies['session']}"}
    ob = _upload(client, h)["topupPayment"]
    assert _card(email).ready is False  # a proposal reminds of nothing until the user confirms it
    client.patch(f"{API}/obligations/{ob['id']}", headers=h, json={"confirmed": True, "amount": 20_000})
    card = _card(email)  # today is 2026-10-20 in the tests, the top-up day the 12th: not paid this month
    assert card.triggered and "20 000" in card.summary and card.evidence_ids == [f"obligation:{ob['id']}"]
    deposit = next(a for a in client.get(f"{API}/accounts", headers=h).json() if a["bank"] == "Otbasy Bank")
    r = client.post(f"{API}/transactions", headers=h, json={"accountId": deposit["id"], "date": "2026-10-14", "amount": 20_000,
                                                            "merchant": "Пополнение депозита", "kind": "transfer_own"})
    assert r.status_code == 201, r.text
    assert _card(email).triggered is False
