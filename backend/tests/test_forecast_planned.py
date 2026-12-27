"""One-off and yearly planned expenses are in the balance forecast, once, in tenge."""
from datetime import timedelta

from app.core.config import as_of
from app.core.db import SessionLocal
from app.services import fx

API = "/api/v1"


def _setup(client, h):
    with SessionLocal() as db:
        fx.store(db, as_of(), {"USD": 470.0})
        db.commit()
    r = client.post(f"{API}/accounts", headers=h, json={"bank": "cash", "name": "KZT", "kind": "cash",
                                                        "currency": "KZT", "balance": 1_000_000})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _add(client, h, days, **body):
    r = client.post(f"{API}/planned-payments", headers=h,
                    json={"name": "Курс", "amount": 100_000, "dueOn": (as_of() + timedelta(days=days)).isoformat(), **body})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _history(client, h, acc, days):
    """Operations from `days` ago to yesterday: the history the probabilities (ADR-0003) wait for."""
    for ago in (days, 1):
        r = client.post(f"{API}/transactions", headers=h, json={
            "date": (as_of() - timedelta(days=ago)).isoformat(), "amount": -3000, "currency": "KZT", "accountId": acc,
            "categoryId": "food", "merchant": "Магазин"})
        assert r.status_code in (200, 201), r.text


def _forecast(client, h, days=30):
    return client.get(f"{API}/forecast/balance?days={days}", headers=h).json()


def test_one_off_in_dollars_then_partly_paid(client, new_user):
    h = new_user
    acc = _setup(client, h)
    pid = _add(client, h, 5, amount=100, currency="USD")
    f = _forecast(client, h)
    assert [f["days"][i]["p50"] for i in (4, 5, 30)] == [1_000_000, 953_000, 953_000]
    assert f["payments"] == [{"date": (as_of() + timedelta(days=5)).isoformat(), "name": "Курс", "amount": 47_000, "confirmed": True}]

    # only the unpaid part is still ahead (the balance entered today already holds today's payment)
    assert client.post(f"{API}/planned-payments/{pid}/settle", headers=h,
                       json={"amount": 40, "accountId": acc}).status_code == 200
    f = _forecast(client, h)
    assert (f["days"][0]["p50"], f["days"][-1]["p50"]) == (1_000_000, 971_800)


def test_paid_item_is_not_repeated_as_everyday_spending(client, new_user):
    h = new_user
    acc = _setup(client, h)
    pid = _add(client, h, 5)
    assert client.post(f"{API}/planned-payments/{pid}/settle", headers=h,
                       json={"accountId": acc, "date": (as_of() - timedelta(days=1)).isoformat()}).status_code == 200
    f = _forecast(client, h)
    assert f["days"][0]["p50"] == f["days"][-1]["p50"] and f["payments"] == []


def test_overdue_yearly_and_beyond_horizon(client, new_user):
    h = new_user
    _setup(client, h)
    _add(client, h, -3, repeat="yearly")  # unpaid: expected tomorrow, the next one is a year away
    _add(client, h, 45, repeat="yearly", amount=50_000)
    _add(client, h, 10, direction="income", amount=1)
    f = _forecast(client, h)
    assert (f["days"][1]["p50"], f["days"][-1]["p50"]) == (900_000, 900_000)
    assert _forecast(client, h, 60)["days"][-1]["p50"] == 850_000


def test_cash_gap_and_exchange_rate_scenario(client, new_user):
    h = new_user
    acc = _setup(client, h)
    _history(client, h, acc, 100)
    _add(client, h, 5, amount=3_000, currency="USD")  # 1 410 000 tenge, more than there is
    f = _forecast(client, h)
    assert f["riskDays"][0]["reason"] == "Платёж «Курс» до поступления дохода"
    # days in a row are one period, not a row of identical lines
    assert len(f["riskDays"]) == 1 and f["riskDays"][0]["until"] > f["riskDays"][0]["date"]
    r = client.post(f"{API}/scenarios/run", headers=h, json={"shocks": [{"type": "fx", "value": 10}], "days": 30})
    assert r.status_code == 200, r.text
    assert (r.json()["base"][-1]["p50"], r.json()["scenario"][-1]["p50"]) == (-410_000, -551_000)


def test_a_new_user_sees_that_the_history_is_short(client, new_user):
    h = new_user
    acc = _setup(client, h)
    for i in range(1, 11):
        r = client.post(f"{API}/transactions", headers=h, json={
            "date": (as_of() - timedelta(days=i)).isoformat(), "amount": -3000, "currency": "KZT", "accountId": acc,
            "categoryId": "food", "merchant": "Магазин"})
        assert r.status_code in (200, 201), r.text
    f = _forecast(client, h)
    assert f["shortHistory"] is True and 10 <= f["historyDays"] < 30
    assert f["quality"] is None  # the backtest numbers hold for a long history only


def test_probabilities_wait_for_90_days_of_history(client, new_user):
    """ADR-0003: under 90 days the line stays; the spread, the risk days and every chance are closed."""
    h = new_user
    acc = _setup(client, h)
    _add(client, h, 5, amount=3_000, currency="USD")  # more than there is: a risk day, were the chance open
    _history(client, h, acc, 60)
    f = _forecast(client, h)
    assert f["probabilistic"] is False and f["needDays"] == 90 and f["historyDays"] == 60
    assert f["riskDays"] == [] and f["historyRiskDays"] is None
    assert all(p["p10"] == p["p50"] == p["p90"] for p in f["days"])
    assert f["summary"]["plan"]["pShortfall"] is None
    r = client.get(f"{API}/resilience", headers=h).json()
    assert r["probabilistic"] is False and r["pShortfall"] is None and 0 <= r["score"] <= 100 and r["historyDays"] == 60


def test_probabilities_open_at_90_days(client, new_user):
    h = new_user
    acc = _setup(client, h)
    _add(client, h, 5, amount=3_000, currency="USD")
    _history(client, h, acc, 90)
    f = _forecast(client, h)
    assert f["probabilistic"] is True and f["riskDays"] and f["summary"]["plan"]["pShortfall"] is not None
    r = client.get(f"{API}/resilience", headers=h).json()
    assert r["probabilistic"] is True and 0 <= r["pShortfall"] <= 1


def test_an_income_window_that_has_begun_is_still_counted(client, new_user):
    """A planned income "from three days ago to the 31st" is still ahead: it comes between tomorrow and its end."""
    h = new_user
    _setup(client, h)
    today = as_of()
    _add(client, h, -3, direction="income", amount=200_000, minimum=100_000, dueTo=(today + timedelta(days=4)).isoformat())
    f = _forecast(client, h, 40)
    assert f["days"][0]["p50"] == 1_000_000 and f["days"][-1]["p50"] > 1_100_000


def test_an_income_window_that_is_over_is_not_waited_for(client, new_user):
    h = new_user
    _setup(client, h)
    today = as_of()
    _add(client, h, -6, direction="income", amount=200_000, minimum=100_000, dueTo=(today - timedelta(days=2)).isoformat())
    f = _forecast(client, h, 40)
    assert f["days"][0]["p50"] == f["days"][-1]["p50"] == 1_000_000
