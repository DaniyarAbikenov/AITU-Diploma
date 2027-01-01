"""A salary due on a day off comes the working day before it (domain/workdays.py)."""
from dataclasses import replace
from datetime import date, timedelta

import numpy as np
import pytest

from app.domain import income_model as im
from app.domain import montecarlo as mc
from app.domain import plan_summary
from app.domain.context import Context
from app.domain.workdays import MAX_SHIFT, is_day_off, paid_on
from app.models import IncomeSource
from app.services import expected_income
from tests.conftest import API
from tests.test_signals import w  # noqa: F401


@pytest.mark.parametrize(("year", "weekdays_off", "working"), [
    # the official calendars of the five-day week
    (2026, ["01-01", "01-02", "01-07", "03-09", "03-23", "03-24", "03-25", "05-01", "05-07", "05-11", "05-27", "07-06",
            "10-26", "12-16"], 247),
    (2027, ["01-01", "01-04", "01-07", "03-08", "03-15", "03-22", "03-23", "03-24", "05-03", "05-07", "05-10", "07-06",
            "10-25", "12-16"], 247),
])
def test_days_off_of_the_year(year, weekdays_off, working):
    days = [date(year, 1, 1) + timedelta(days=i) for i in range(365)]
    assert [f"{d:%m-%d}" for d in days if d.weekday() < 5 and is_day_off(d)] == weekdays_off
    assert sum(not is_day_off(d) for d in days) == working


@pytest.mark.parametrize(("due", "paid"), [
    (date(2026, 11, 5), date(2026, 11, 5)),  # a working Thursday
    (date(2026, 12, 5), date(2026, 12, 4)),  # Saturday
    (date(2026, 12, 20), date(2026, 12, 18)),  # Sunday
    (date(2027, 3, 24), date(2027, 3, 19)),  # Nauryz with the weekend and the moved day off
    (date(2027, 5, 10), date(2027, 5, 6)),  # the day off moved from 9 May, after 7 May and the weekend
    (date(2027, 1, 1), date(2026, 12, 31)),  # into the year before
    (date(2027, 3, 9), date(2027, 3, 9)),  # Oraza ait is not a day off
])
def test_paid_on(due, paid):
    assert paid_on(due) == paid


def test_no_run_of_days_off_is_longer_than_the_look_ahead():
    first = date(2022, 1, 10)
    assert max((d - paid_on(d)).days for d in (first + timedelta(days=i) for i in range(3650))) < MAX_SHIFT


def salary(day, amount=300_000.0, **kw):
    p = im.monthly_payout("Зарплата", amount, day, True, False)
    return replace(p, before_day_off=True, **kw)


def jumps(as_of, payouts, days):
    ctx = Context(as_of=as_of, balance=0, obligations=[], incomes=[], txs=[], cat_names={}, cat_fx={}, payouts=payouts)
    path = mc.simulate(ctx, days, 1, 1)[0]
    got = {as_of + timedelta(days=int(i) + 1): float(v) for i, v in enumerate(np.diff(path)) if v}
    assert plan_summary.income_dates(ctx, days) == sorted(got)  # the summary names the days the money comes on
    return got


def test_forecast_pays_before_the_weekend():
    assert list(jumps(date(2026, 11, 30), [salary(5)], 40)) == [date(2026, 12, 4), date(2027, 1, 5)]


def test_salary_that_has_come_before_the_weekend_is_not_added_again():
    # Friday 4 December: the money is in the balance, the calendar date is still ahead
    assert jumps(date(2026, 12, 4), [salary(5)], 10) == {}


def test_payout_from_beyond_the_horizon_comes_inside():
    # 31 January 2027 is a Sunday: paid on Friday the 29th, the last day of the horizon
    assert list(jumps(date(2027, 1, 19), [salary(31)], 10)) == [date(2027, 1, 29)]


def test_amount_is_of_the_month_the_payout_is_due_in():
    # 1 May 2027 is a holiday on Saturday: the money of May comes on 30 April
    p = salary(1, schedule={"2027-05": (500_000.0, 500_000.0)})
    assert jumps(date(2027, 4, 5), [p], 60) == {date(2027, 4, 30): 500_000.0}


def test_other_incomes_and_measured_delays_keep_their_dates():
    pension = im.monthly_payout("Пенсия", 100_000.0, 5, True, False)
    assert list(jumps(date(2026, 11, 30), [pension], 10)) == [date(2026, 12, 5)]
    late = Context(as_of=date(2026, 11, 30), balance=0, obligations=[], incomes=[], txs=[], cat_names={}, cat_fx={},
                   payouts=[salary(5, delays=(-1,))])
    assert np.flatnonzero(np.diff(mc.simulate(late, 10, 1, 1)[0])).tolist() == [3]  # one day early, not two


@pytest.mark.parametrize(("kind", "confirmed", "moves"), [
    ("salary", True, True), ("salary", False, False), ("rental", True, False), ("other", True, False),
])
def test_only_a_confirmed_salary_follows_the_rule(w, kind, confirmed, moves):
    w.db.add(IncomeSource(user_id=w.u.id, name="Доход", amount_minor=100, day_of_month=5, confirmed=confirmed, kind=kind))
    w.db.flush()
    [p] = expected_income.load(w.db, w.u, date(2026, 10, 20))
    assert p.before_day_off is moves


def test_calendar_gets_the_days_that_differ(client, new_user):
    body = {"name": "Оклад", "amount": 300_000, "dayOfMonth": 5, "confirmed": True}
    i = client.post(f"{API}/income-sources", headers=new_user, json=body).json()
    # today is 20 October 2026: 5 December is a Saturday, 5 November a working day
    assert i["paidOn"]["2026-12"] == "2026-12-04" and "2026-11" not in i["paidOn"]
    rent = client.post(f"{API}/income-sources", headers=new_user, json={**body, "kind": "rental"}).json()
    assert rent["paidOn"] == {}
