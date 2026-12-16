"""A plan item that ends (a stipend until July) or differs by the month (winter heating), as of 2026-10-20."""
from datetime import date

from app.engine.income_model import month_expected
from tests.conftest import API
from tests.test_obligation_changes import add, h  # noqa: F401 (fixture)

# winter is dear, summer cheap: the average is 1
HEATING = [1.3, 1.3, 1.2, 1, 0.8, 0.7, 0.7, 0.7, 0.8, 1, 1.2, 1.3]
NO_SUMMER = [1, 1, 1, 1, 1, 1, 0, 0, 1, 1, 1, 1]


def income(client, h, **kw):
    body = {"name": "Стипендия", "amount": 40_000, "dayOfMonth": 1} | kw
    r = client.post(f"{API}/income-sources", headers=h, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def test_a_seasonal_payment_takes_the_amount_of_each_month(client, h):
    o = add(client, h, amount=20_000, season=HEATING)
    assert (o["amount"], o["stepAmount"]) == (20_000, 20_000)  # October
    assert (o["monthly"]["2026-12"], o["monthly"]["2027-07"]) == (26_000, 14_000)
    ahead = client.get(f"{API}/obligations/calendar?months=3", headers=h).json()["months"]
    assert [m["regular"] for m in ahead] == [24_000, 26_000, 26_000]  # Nov, Dec, Jan
    r = client.patch(f"{API}/obligations/{o['id']}", headers=h, json={"amount": 20_000, "season": HEATING})
    assert r.json()["stepAmount"] == 20_000  # saving the form again changes nothing
    r = client.patch(f"{API}/obligations/{o['id']}", headers=h, json={"season": None})
    assert (r.json()["season"], r.json()["monthly"]) == (None, None)


def test_a_season_is_refused_where_the_schedule_is_fixed(client, h):
    r = client.post(f"{API}/obligations", headers=h, json={"name": "Кредит", "kind": "credit", "amount": 10_000,
                                                           "dayOfMonth": 5, "season": HEATING})
    assert r.status_code == 422
    o = add(client, h, season=HEATING)
    r = client.patch(f"{API}/obligations/{o['id']}", headers=h, json={"kind": "installment"})
    assert r.json()["season"] is None
    r = client.patch(f"{API}/obligations/{o['id']}", headers=h, json={"season": [1] * 11})
    assert r.status_code == 422


def test_an_income_that_ends_pays_nothing_after_its_last_month(client, h):
    i = income(client, h, endsAt="2027-06", season=None)
    assert i["monthly"]["2027-06"] == 40_000 and i["monthly"]["2027-07"] == 0
    assert client.post(f"{API}/income-sources", headers=h,
                       json={"name": "X", "amount": 1, "dayOfMonth": 1, "startsAt": "2027-01", "endsAt": "2026-12"}
                       ).status_code == 422
    over = income(client, h, name="Старый грант", endsAt="2026-09")
    assert not any(over["monthly"].values())
    ahead = client.get(f"{API}/obligations/calendar?months=1", headers=h).json()
    assert ahead["income"] == 40_000  # the grant that has ended is not counted


def test_the_engines_read_the_month_of_the_payout(client, h):
    from sqlalchemy import select

    from app.core.db import SessionLocal
    from app.models import IncomeSource, User
    from app.services import expected_income

    i = income(client, h, endsAt="2027-06", season=NO_SUMMER[:])
    with SessionLocal() as db:
        u = db.get(User, db.get(IncomeSource, int(i["id"])).user_id)
        [p] = expected_income.load(db, u, date(2026, 10, 20))
    assert p.bounds("2027-06") == (40_000, 40_000)
    assert p.bounds("2027-07") is None and p.bounds("2027-09") is None
    assert month_expected([p], ["2027-05", "2027-06", "2027-07"]) == 0  # the poorest of the months


def test_an_income_near_its_end_is_a_notification(client, h):
    income(client, h, endsAt="2026-11")
    got = client.get(f"{API}/notifications", headers=h).json()
    items = got["items"] if isinstance(got, dict) else got
    [n] = [x for x in items if x["kind"] == "income_ends"]
    assert (n["date"], n["facts"]["amount"], n["target"]) == ("2026-11-01", 40_000, "payments#incomes")
