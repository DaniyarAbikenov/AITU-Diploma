"""Days that are not one day: an income that arrives from a day to a day, a payment that may be made until a day."""
from datetime import date

from app.domain import safe_to_spend as sts
from app.models import Transaction
from app.services import limit_chance, limit_inputs, notifications
from tests.conftest import API
from tests.test_limit_chance import past_salaries, rent, snap
from tests.test_limit_modes import D, op, person, plan, salary  # noqa: F401


def test_window_and_deadline():
    assert sts.payout_window(date(2026, 1, 1), None) == (date(2025, 12, 22), date(2026, 1, 11))
    assert sts.payout_window(date(2026, 1, 4), 2) == (date(2026, 1, 2), date(2026, 1, 4))
    assert sts.payout_window(date(2026, 3, 3), 28) == (date(2026, 2, 28), date(2026, 3, 3))  # from the month before
    assert sts.deadline(date(2026, 1, 7), 7) == date(2026, 2, 7)
    assert sts.deadline(date(2026, 1, 7), 20) == date(2026, 1, 20)
    assert sts.deadline(date(2026, 1, 7), None) == date(2026, 1, 7)


def test_an_operation_far_from_the_date_says_nothing_about_delays(person):  # noqa: F811
    client, h, db, u, acc = person
    salary(client, h, 25)
    past_salaries(db, u, acc, 26, 27, 28)
    op(db, u, acc, date(2026, 6, 9), 400_000, "income", "Зарплата")  # 16 days early
    db.commit()
    far = db.query(Transaction).filter_by(user_id=u.id, booked_on=date(2026, 6, 9)).one()
    source = snap(db, u).incomes[0].id
    assert client.post(f"{API}/income-sources/{source}/receipts", headers=h,
                       json={"transactionId": str(far.id), "period": "2026-06-25"}).status_code in (200, 201)
    assert sorted(limit_chance.payout_delays(snap(db, u))[source]) == [1, 2, 3]


def test_a_range_of_days_narrows_the_delays(person):  # noqa: F811
    client, h, db, u, acc = person
    salary(client, h, 25)
    source = snap(db, u).incomes[0].id
    out = client.patch(f"{API}/income-sources/{source}", headers=h, json={"dayFrom": 22}).json()
    assert (out["dayFrom"], out["dayOfMonth"]) == (22, 25)
    past_salaries(db, u, acc, 22, 23, 24)
    past_salaries(db, u, acc, 29, month=6)  # after the range: not this payout
    assert sorted(limit_chance.payout_delays(snap(db, u))[source]) == [-3, -2, -1]
    assert client.patch(f"{API}/income-sources/{source}", headers=h, json={"dayFrom": 25}).json()["dayFrom"] is None


def test_money_that_came_inside_the_range_moves_the_horizon_on(person):  # noqa: F811
    client, h, db, u, acc = person
    salary(client, h, 5)
    source = snap(db, u).incomes[0].id
    client.patch(f"{API}/income-sources/{source}", headers=h, json={"dayFrom": D.day})
    assert snap(db, u).sts.next_income.day == 5
    before = snap(db, u).sts.days
    op(db, u, acc, D, 400_000, "income", "Зарплата")
    db.commit()
    assert snap(db, u).sts.days > before + 20


def test_a_payment_with_a_window_is_counted_on_its_last_day(person):  # noqa: F811
    client, h, db, u, acc = person
    salary(client, h, 5)
    rent(client, h, 10_000_000, (D.day % 28) + 1)
    s = snap(db, u)
    ob, limit = s.obligations[0], s.sts
    assert limit.deficit_minor and limit.payments
    assert client.patch(f"{API}/obligations/{ob.id}", headers=h, json={"payUntil": 10}).json()["payUntil"] == 10
    s = snap(db, u)
    assert not s.sts.payments  # its last day is after the next payout: not in this horizon
    assert not s.sts.deficit_minor


def test_a_payment_whose_day_has_passed_is_still_due_until_its_last_day():
    monthly = [(1, 50_000, "Аренда", "ob_1", None, {"2026-12": 50_000, "2027-01": 50_000}, 20)]
    today = date(2026, 12, 21)
    assert [(p.due, p.amount_minor) for p in sts.payments_in(today, 31, monthly, [])] == [(date(2027, 1, 20), 50_000)]
    assert sts.payments_in(today, 10, monthly, []) == []  # the window ends after the horizon
    paid = [(1, 50_000, "Аренда", "ob_1", None, {"2026-12": 0, "2027-01": 50_000}, 20)]
    assert [p.due for p in sts.payments_in(date(2026, 12, 5), 50, paid, [])] == [date(2027, 1, 20)]


def test_a_payment_is_not_late_before_its_deadline(person):  # noqa: F811
    client, h, db, u, acc = person
    past = D.day - 2
    rent(client, h, 1_000, past)
    ob = snap(db, u).obligations[0]
    late = lambda: [i for i in notifications.payments(snap(db, u)) if i.kind == "payment_late"]  # noqa: E731
    assert late()
    client.patch(f"{API}/obligations/{ob.id}", headers=h, json={"payUntil": D.day + 1})
    assert not late()
    same = client.patch(f"{API}/obligations/{ob.id}", headers=h, json={"payUntil": past}).json()
    assert same["payUntil"] == past  # until that day of the next month
