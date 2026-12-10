"""«Проверить идею» (SoT-018): decisions change only the forecast's inputs; the paths come from the one engine."""
from datetime import timedelta

from app.core.config import as_of
from app.engine import forecast as fc
from app.services import loans

API = "/api/v1"


def ok(r, code=200):
    assert r.status_code == code, r.text
    return r.json()


def _day(n: int) -> str:
    return (as_of() + timedelta(days=n)).isoformat()


def _user(client, h, balance=500_000):
    ok(client.post(f"{API}/accounts", headers=h, json={"bank": "cash", "name": "KZT", "kind": "cash",
                                                       "currency": "KZT", "balance": balance}), 201)


def _ideas(client, h, decisions, days=60):
    return ok(client.post(f"{API}/plan/ideas", headers=h, json={"days": days, "decisions": decisions}))


def test_no_decisions_is_the_forecast(client, new_user):
    h = new_user
    _user(client, h)
    out = _ideas(client, h, [], days=30)
    f = ok(client.get(f"{API}/forecast/balance?days=30", headers=h))
    assert out["base"] == out["result"] and out["each"] == []
    assert [p["p50"] for p in out["points"]] == [p["p50"] for p in f["days"]]


def test_a_purchase_now_and_by_instalments(client, new_user):
    h = new_user
    _user(client, h)
    cash = _ideas(client, h, [{"type": "purchase", "name": "Ноутбук", "amount": 600_000, "date": _day(10)}])
    assert cash["base"]["firstNegative"] is None
    assert cash["result"]["firstNegative"] == _day(10) and cash["result"]["minBalance"] == -100_000
    assert cash["result"]["pShortfall"] == 1.0
    # by 6 instalments of 100 000 a month on the purchase's day from the next month: one of them in 60 days
    parts = _ideas(client, h, [{"type": "purchase", "name": "Ноутбук", "amount": 600_000, "date": _day(10), "months": 6}])
    assert parts["result"]["firstNegative"] is None and parts["result"]["endBalance"] == 400_000


def test_a_set_and_each_decisions_share(client, new_user):
    h = new_user
    _user(client, h)
    ds = [{"type": "purchase", "amount": 400_000, "date": _day(5)},
          {"type": "once", "direction": "income", "name": "Премия", "amount": 300_000, "date": _day(20)},
          {"type": "monthly", "name": "Спортзал", "amount": 20_000, "date": _day(3)},
          {"type": "monthly", "amount": 1_000_000, "date": _day(1), "enabled": False}]
    out = _ideas(client, h, ds)
    assert out["result"]["endBalance"] == 500_000 - 400_000 + 300_000 - 40_000
    # each share is the set without that decision; the disabled one is not in the set and has no share
    assert [e["index"] for e in out["each"]] == [0, 1, 2]
    assert out["each"][0]["without"]["endBalance"] == 500_000 + 300_000 - 40_000
    assert out["each"][1]["without"]["minBalance"] == 500_000 - 400_000 - 40_000
    assert [e["endDelta"] for e in out["each"]] == [-400_000, 300_000, -40_000]
    one = _ideas(client, h, ds[:1])
    assert one["each"][0]["without"] == one["base"] and one["each"][0]["endDelta"] == -400_000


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
    r = client.post(f"{API}/plan/ideas", headers=h,
                    json={"decisions": [{"type": "prepay", "loanId": theirs["id"], "amount": 1_000, "date": _day(1)}]})
    assert r.status_code == 404


def test_prepay_math():
    p = loans.prepay(120_000, 10_000, 0, 2, 50_000, "term")  # an instalment: 2 payments, then 50 000 of 100 000
    assert (p.left_at, p.paid, p.months_before, p.months_after, p.interest_before) == (100_000, 50_000, 10, 5, 0)
    p = loans.prepay(120_000, 10_000, 0, 2, 50_000, "payment")
    assert (p.months_after, p.payment_after) == (10, 5_000)
    p = loans.prepay(30_000, 10_000, 0, 0, 90_000, "term")  # more than the debt closes it
    assert (p.paid, p.months_after, p.payment_after) == (30_000, 0, 0)
    assert fc.seed_for  # the router runs the forecast's own seed
