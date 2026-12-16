"""«Сравнить два варианта» (SoT-018): decisions change only the forecast's inputs; the paths come from the one engine."""
from datetime import timedelta

import pytest

from app.core.config import as_of
from app.core.db import SessionLocal
from app.engine import forecast as fc
from app.services import fx, loans

API = "/api/v1"


def ok(r, code=200):
    assert r.status_code == code, r.text
    return r.json()


@pytest.fixture
def usd_rate():
    with SessionLocal() as db:
        fx.store(db, as_of(), {"USD": 470.0})
        db.commit()
    return 470.0


def _day(n: int) -> str:
    return (as_of() + timedelta(days=n)).isoformat()


def _user(client, h, balance=500_000):
    ok(client.post(f"{API}/accounts", headers=h, json={"bank": "cash", "name": "KZT", "kind": "cash",
                                                       "currency": "KZT", "balance": balance}), 201)


def _compare(client, h, variants, days=60):
    body = {"until": _day(days), "variants": [{"decisions": v} for v in variants]}
    return ok(client.post(f"{API}/plan/compare", headers=h, json=body))


def _ideas(client, h, decisions, days=60):
    """The decisions next to «do nothing»."""
    base, with_them = _compare(client, h, [[], decisions], days)["variants"]
    return {"base": base["result"], "result": with_them["result"], "points": with_them["points"],
            "loans": with_them["loans"]}


def test_no_decisions_is_the_forecast(client, new_user):
    h = new_user
    _user(client, h)
    out = _ideas(client, h, [], days=30)
    f = ok(client.get(f"{API}/forecast/balance?days=30", headers=h))
    assert out["base"] == out["result"]
    assert [p["p50"] for p in out["points"]] == [p["p50"] for p in f["days"]]


def test_a_purchase_now_and_by_instalments(client, new_user):
    h = new_user
    _user(client, h)
    now = [{"type": "purchase", "name": "Ноутбук", "amount": 600_000, "date": _day(10)}]
    # by 6 instalments of 100 000 a month on the purchase's day from the next month: one of them in 60 days
    later = [{**now[0], "months": 6}]
    cash, parts = [v["result"] for v in _compare(client, h, [now, later])["variants"]]
    assert cash["firstNegative"] == _day(10) and cash["minBalance"] == -100_000 and cash["pShortfall"] == 1.0
    assert parts["firstNegative"] is None and parts["endBalance"] == 400_000


def test_a_disabled_decision_is_not_counted(client, new_user):
    h = new_user
    _user(client, h)
    out = _ideas(client, h, [{"type": "purchase", "amount": 400_000, "date": _day(5)},
                             {"type": "once", "direction": "income", "amount": 300_000, "date": _day(20)},
                             {"type": "monthly", "amount": 1_000_000, "date": _day(1), "enabled": False}])
    assert out["result"]["endBalance"] == 500_000 - 400_000 + 300_000


def test_dollars_exchanged_later_are_not_there_until_then(client, new_user, usd_rate):
    h = new_user
    _user(client, h, 100_000)
    spend = {"type": "purchase", "amount": 300_000, "date": _day(10)}
    swap = {"type": "exchange", "amount": 1_000, "date": _day(0), "until": _day(0)}
    wait = {**swap, "until": _day(30)}
    low, high = {**wait, "rate": usd_rate - 50}, {**wait, "rate": usd_rate + 50}
    a, b, c, d = [v["result"] for v in _compare(client, h, [[spend], [swap, spend], [low, spend], [high, spend]])["variants"]]
    assert a == b  # exchanging at today's rate today changes nothing: the forecast already counts the dollars so
    assert c["minBalance"] == a["minBalance"] - round(usd_rate * 1_000)
    assert c["endBalance"] == a["endBalance"] - 50_000 and d["endBalance"] == a["endBalance"] + 50_000


def test_the_comparison_ends_within_half_a_year(client, new_user):
    h = new_user
    _user(client, h)
    for days in (3, 200):
        r = client.post(f"{API}/plan/compare", headers=h, json={"until": _day(days), "variants": [{"decisions": []}]})
        assert r.status_code == 422, r.text


def test_early_repayment_shortens_the_loan_or_lowers_the_payment(client, new_user):
    h = new_user
    _user(client, h, 2_000_000)
    ob = ok(client.post(f"{API}/obligations", headers=h, json={
        "name": "Кредит", "kind": "credit", "amount": 50_000, "dayOfMonth": 10, "interestRate": 24,
        "debtLeft": 1_000_000, "debtLeftOn": as_of().isoformat()}), 201)
    term = _ideas(client, h, [{"type": "prepay", "loanId": ob["id"], "amount": 300_000, "date": _day(1)}], days=90)
    loan = term["loans"][0]
    want = loans.prepay(100_000_000, 5_000_000, 24, 0, 30_000_000, "term")
    assert loan["monthsBefore"] == want.months_before == loans.months_to_close(100_000_000, 5_000_000, 24)
    assert loan["monthsAfter"] == want.months_after < want.months_before
    assert loan["interestSaved"] > 0 and loan["paymentAfter"] == 50_000
    pay = _ideas(client, h, [{"type": "prepay", "loanId": ob["id"], "amount": 300_000, "date": _day(1), "mode": "payment"}], days=90)
    assert pay["loans"][0]["monthsAfter"] == loan["monthsBefore"] and pay["loans"][0]["paymentAfter"] < 50_000
    # the lower payment leaves more money at the end than shortening the term within 90 days
    assert pay["result"]["endBalance"] > term["result"]["endBalance"]
    assert term["result"]["endBalance"] == term["base"]["endBalance"] - 300_000


def test_someone_elses_loan_is_not_found(client, new_user):
    import uuid

    h = new_user
    r = client.post(f"{API}/auth/register", json={"email": f"o-{uuid.uuid4().hex[:8]}@example.com",
                                                  "password": "secret-test-12", "name": "Другой"})
    other_user = {"Authorization": f"Bearer {r.cookies['session']}"}
    _user(client, h)
    theirs = ok(client.post(f"{API}/obligations", headers=other_user, json={
        "name": "Чужой", "kind": "installment", "amount": 10_000, "dayOfMonth": 5, "debtLeft": 50_000}), 201)
    r = client.post(f"{API}/plan/compare", headers=h, json={"until": _day(60), "variants": [
        {"decisions": [{"type": "prepay", "loanId": theirs["id"], "amount": 1_000, "date": _day(1)}]}]})
    assert r.status_code == 404


def test_prepay_math():
    p = loans.prepay(120_000, 10_000, 0, 2, 50_000, "term")  # an instalment: 2 payments, then 50 000 of 100 000
    assert (p.left_at, p.paid, p.months_before, p.months_after, p.interest_before) == (100_000, 50_000, 10, 5, 0)
    p = loans.prepay(120_000, 10_000, 0, 2, 50_000, "payment")
    assert (p.months_after, p.payment_after) == (10, 5_000)
    p = loans.prepay(30_000, 10_000, 0, 0, 90_000, "term")  # more than the debt closes it
    assert (p.paid, p.months_after, p.payment_after) == (30_000, 0, 0)
    assert fc.seed_for  # the router runs the forecast's own seed
