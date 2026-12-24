"""The daily limit with a probability (services/limit_chance): the same as the simple one when nothing is uncertain, and
moved only by late payouts, income that is not confirmed and the rate."""
import random
from datetime import date, timedelta

import numpy as np
import pytest

from app.domain import montecarlo as mc
from app.domain.context import Context
from app.domain.income_model import Payout, planned_payout
from app.insights.snapshot import Snapshot
from app.models import FxRate, Obligation
from app.services import limit_chance, sysvars
from tests.conftest import API
from tests.test_limit_modes import D, op, person, plan, salary  # noqa: F401


def snap(db, u):
    db.expire_all()
    return Snapshot(db, u)


def past_salaries(db, u, acc, *days, month=9):
    """One salary a month back from `month`, on these days of the month (the calendar says the 25th)."""
    for k, day in enumerate(days):
        op(db, u, acc, date(2026, month - k, day), 400_000, "income", "Зарплата")
    db.commit()


def rent(client, h, amount, day):
    assert client.post(f"{API}/obligations", headers=h, json={"name": "Аренда", "kind": "rent", "amount": amount,
                                                              "dayOfMonth": day}).status_code == 201


def test_without_uncertainty_it_is_the_simple_limit(person):  # noqa: F811
    client, h, db, u, acc = person
    salary(client, h, 5)
    rnd = random.Random(5)
    for _ in range(12):
        for o in db.query(Obligation).filter_by(user_id=u.id):
            db.delete(o)
        for k in range(rnd.randint(0, 4)):
            db.add(Obligation(user_id=u.id, name=f"П{k}", kind="rent", amount_minor=rnd.randint(1, 60_000) * 100,
                              day_of_month=rnd.randint(1, 31), confirmed=True))
        db.commit()
        s = snap(db, u)
        if s.sts.mode != "normal":
            continue
        r = limit_chance.compute(s)
        assert (r.limit_daily_minor, r.chance) == (s.sts.limit_daily_minor, 1.0)


def test_late_payouts_lower_it_by_the_days_to_wait(person):  # noqa: F811
    client, h, db, u, acc = person
    salary(client, h, 25)  # five days ahead: 300 000 ÷ 5 = 60 000 a day
    past_salaries(db, u, acc, 25, 29)
    s = snap(db, u)
    r = limit_chance.compute(s)
    assert (r.limit_daily_minor, r.chance, r.delays_known) == (60_000_00, 1.0, False)  # two payouts: not enough
    past_salaries(db, u, acc, 25, 29, month=7)
    s = snap(db, u)
    assert sorted(next(iter(limit_chance.payout_delays(s).values()))) == [0, 0, 4, 4]
    r = limit_chance.compute(s)
    assert s.sts.limit_daily_minor == 60_000_00  # the main figure does not move
    assert r.limit_daily_minor == 33_333_00 and r.delays_known and r.delays_vary  # nine days
    assert r.chance == pytest.approx(0.5, abs=0.05)
    sysvars.put(db, "limit.alpha", 0.5, None)
    assert limit_chance.compute(snap(db, u)).limit_daily_minor in (33_333_00, 60_000_00)
    db.rollback()


def test_a_payment_after_the_calendar_payday_counts_when_the_payout_is_late(person):  # noqa: F811
    client, h, db, u, acc = person
    salary(client, h, 25)
    rent(client, h, 250_000, 27)
    past_salaries(db, u, acc, 29, 29, 29)
    s = snap(db, u)
    r = limit_chance.compute(s)
    assert s.sts.deficit_minor == 0 and r.limit_daily_minor == 5_555_00 and r.chance == 0.0  # 50 000 ÷ 9 days


def test_an_early_payout_shortens_the_wait(person):  # noqa: F811
    client, h, db, u, acc = person
    salary(client, h, 25)
    past_salaries(db, u, acc, 23, 23, 23)
    assert limit_chance.compute(snap(db, u)).limit_daily_minor == 100_000_00  # three days instead of five


def test_an_advance_is_not_taken_for_a_late_salary(person):  # noqa: F811
    client, h, db, u, acc = person
    salary(client, h, 5)
    assert client.post(f"{API}/income-sources", headers=h, json={"name": "Аванс", "amount": 300_000, "dayOfMonth": 20}).status_code == 201
    for m in (6, 7, 8, 9):
        op(db, u, acc, date(2026, m, 5), 400_000, "income", "ТОО Ромашка")
        op(db, u, acc, date(2026, m, 20), 300_000, "income", "ТОО Ромашка")
    db.commit()
    assert all(set(v) == {0} for v in limit_chance.payout_delays(snap(db, u)).values())


def _planned_income(client, h, **extra):
    r = client.post(f"{API}/planned-payments", headers=h, json={"name": "Возврат долга", "direction": "income",
                                                                "amount": 100_000, "dueOn": "2026-10-25", **extra})
    assert r.status_code == 201, r.text
    return r.json()


def test_a_planned_income_counts_in_the_limit_only_by_what_comes_for_sure(person):  # noqa: F811
    client, h, db, u, acc = person
    rent(client, h, 290_000, 18)  # thirty days without a payout, nearly all of the money goes on the last ones
    created = _planned_income(client, h)
    assert created["minimum"] is None  # nothing is promised: the limit does not count it
    alone = snap(db, u).sts.limit_daily_minor
    client.patch(f"{API}/planned-payments/{created['id']}", headers=h, json={"minimum": 100_000})
    s = snap(db, u)
    assert s.sts.limit_daily_minor > alone  # the whole amount for sure: as the money on the account
    client.patch(f"{API}/planned-payments/{created['id']}", headers=h, json={"minimum": 40_000})
    mid = snap(db, u).sts.limit_daily_minor
    assert alone <= mid <= s.sts.limit_daily_minor  # a smaller sure part counts for less


def test_a_minimum_above_the_amount_and_expense_fields_on_an_income(person):  # noqa: F811
    client, h, db, u, acc = person
    bad = client.post(f"{API}/planned-payments", headers=h, json={"name": "X", "direction": "income", "amount": 100,
                                                                  "dueOn": "2026-10-25", "minimum": 200})
    assert bad.status_code == 422
    ok = _planned_income(client, h, minimum=0, mandatory=True, movable=True)
    assert ok["minimum"] is None and ok["mandatory"] is False and ok["movable"] is False


def test_the_sure_part_comes_in_every_future():
    ctx = Context(as_of=D, balance=0, obligations=[], incomes=[], txs=[], cat_names={}, cat_fx={},
                  payouts=[planned_payout("Премия", 100_000, D + timedelta(days=3), sure=40_000)])
    inc = mc.draw_income(ctx, 5, 500, 1)
    assert (inc[:, 2] >= 40_000).all() and inc[:, 2].min() == 40_000  # some futures bring only the sure part
    assert inc[:, 2].max() > 40_000


def test_income_of_a_day_comes_after_its_payment(person):  # noqa: F811
    client, h, db, u, acc = person
    rent(client, h, 310_000, 28)
    for day, helps in (("2026-10-28", False), ("2026-10-27", True)):
        made = client.post(f"{API}/planned-payments", headers=h, json={"name": "Возврат", "direction": "income",
                                                                       "amount": 500_000, "dueOn": day}).json()
        s = snap(db, u)
        s.limit_settings["limit.alpha"] = 0.5  # the middle future: the money comes in it
        assert (limit_chance.compute(s).limit_daily_minor > 0) is helps
        client.delete(f"{API}/planned-payments/{made['id']}", headers=h)


def test_the_rate_moves_a_foreign_payment(person):  # noqa: F811
    client, h, db, u, acc = person
    if not db.query(FxRate).filter_by(currency="USD").first():
        db.add(FxRate(currency="USD", rate=500.0, rate_date=D))
    salary(client, h, 5)
    db.add(Obligation(user_id=u.id, name="Кредит", kind="credit", amount_minor=200_00, currency="USD", day_of_month=1, confirmed=True))
    db.commit()
    s = snap(db, u)
    a = limit_chance.compute(s)
    s.limit_settings["limit.fx_daily_sd"] = 0.05
    b = limit_chance.compute(s)
    assert b.limit_daily_minor < a.limit_daily_minor and b.chance < a.chance


def test_it_is_stable_grows_with_money_and_never_negative(person):  # noqa: F811
    client, h, db, u, acc = person
    salary(client, h, 25)
    past_salaries(db, u, acc, 25, 27, 30, 24)
    rent(client, h, 80_000, 22)
    prev = -1
    for money in (-50_000, 10_000, 90_000, 200_000, 300_000):
        s = snap(db, u)
        s.__dict__["liquid_minor"] = money * 100
        r = limit_chance.compute(s)
        assert r == limit_chance.compute(s) and r.limit_daily_minor >= max(0, prev) and 0 <= r.chance <= 1
        prev = r.limit_daily_minor


def test_the_screen_gets_it_next_to_the_limit_and_lives_without_it(person, monkeypatch):  # noqa: F811
    client, h, db, u, acc = person
    salary(client, h, 25)
    p = plan(client, h)
    assert p["odds"] == {"limitDaily": p["limitDaily"], "chance": 1.0, "confidence": 0.9, "delaysKnown": False, "delaysVary": False}

    def broken(*_a, **_k):
        raise RuntimeError
    monkeypatch.setattr(limit_chance, "compute", broken)
    client.put(f"{API}/money-plan/strategy", headers=h, json={"strategy": None})  # drops the cached answer
    q = plan(client, h)
    assert q["odds"] is None and q["limitDaily"] == p["limitDaily"]


def test_delays_do_not_move_the_other_draws():
    pay = [Payout("А", "expected", 80, 100, 0.7, day=10, source=1), Payout("Б", "expected", 50, 60, 0.5, on=D + timedelta(days=9))]
    ctx = Context(D, 0, [], [], [], {}, {}, payouts=pay)
    base = mc.draw_income(ctx, 30, 500, 3)
    ctx.payouts = [Payout("А", "expected", 80, 100, 0.7, day=10, source=1, delays=(3,)), pay[1]]
    late = mc.draw_income(ctx, 30, 500, 3)
    day = (date(2026, 11, 10) - D).days - 1
    assert np.allclose(base[:, day], late[:, day + 3]) and not late[:, day].any()
    assert np.allclose(np.delete(base, [day, day + 3], 1), np.delete(late, [day, day + 3], 1))


def test_an_early_draw_of_a_payout_that_has_not_come_lands_tomorrow():
    """A payout due tomorrow whose past ones came 3 days early has not come today: it arrives tomorrow, not never."""
    ctx = Context(D, 0, [], [], [], {}, {}, payouts=[Payout("А", "confirmed", 100, 100, 1.0, day=(D + timedelta(days=1)).day,
                                                             source=1, delays=(-3, 0))])
    inc = mc.draw_income(ctx, 5, 400, 4)
    assert (inc[:, 0] > 0).any() and ((inc > 0).sum(axis=1) == 1).all()  # every draw has it once, none lost
