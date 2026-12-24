"""The daily limit v2: the numeric test cases of research/safe-limit/spec.md, the properties of spec-v2.md and the inputs
(services/limit_inputs). Amounts in tenge; E = 2 000 a day unless a case says otherwise."""
import random
import uuid
from datetime import date, timedelta
from fractions import Fraction

import pytest

from app.core.db import SessionLocal
from app.domain.safe_to_spend import Payment, compute, safe_daily
from app.insights.snapshot import Snapshot
from app.models import Account, ImportBatch, IncomeSource, Obligation, Transaction, User
from app.services import gap_radar, limit_inputs, sysvars
from tests.conftest import API

T = date(2026, 12, 1)


def run(money, days, pay=(), e=2000, levels=None):
    """pay: (day of the horizon, amount[, ref])."""
    items = [Payment(T + timedelta(days=p[0] - 1), p[1] * 100, f"p{i}", p[2] if len(p) > 2 else f"ob_{i}")
             for i, p in enumerate(pay)]
    return compute(T, money * 100, [], [], items, lambda _d: Fraction(e * 100), no_income_days=days, levels=levels)


# number in the spec: money, days, payments, E -> mode, free a day, limit, deficit
CASES = {
    "1 heavy payments": (300_000, 30, [(30, 180_000)], 2000, "normal", 2000, 4000, 0),
    "2 deficit": (250_000, 30, [(30, 280_000)], 2000, "needs", 0, 2000, 90_000),
    "3 overdue with penalties": (200_000, 20, [(1, 48_000), (20, 60_000)], 2000, "normal", 2600, 4600, 0),
    "4 many small": (150_000, 20, [(3, 40_000), (5, 33_000), (18, 20_000)], 2000, "normal", 850, 2850, 0),
    "5 voluntary payment": (120_000, 10, [(10, 30_000)], 2000, "normal", 7000, 9000, 0),
    "5 without it": (120_000, 10, [], 2000, "normal", 10_000, 12_000, 0),
    "6 overdraft": (45_000, 10, [(10, 10_000)], 2000, "normal", 1500, 3500, 0),
    "8 irregular": (60_000, 14, [(14, 20_000)], 2000, "normal", 857, 2857, 0),
    "9 no income": (90_000, 30, [], 2000, "normal", 1000, 3000, 0),
    "10 pension": (74_919, 30, [(30, 18_000)], 1839, "normal", 58, 1897, 0),
    "11 late salary": (40_000, 30, [(5, 15_000)], 2000, "survival", 0, 1333, 35_000),
    "12 windfall": (160_000, 25, [(25, 40_000)], 2000, "normal", 2800, 4800, 0),
    "13 currency": (500_000, 20, [(20, 160_680)], 2000, "normal", 14_966, 16_966, 0),
    "14 dependents": (300_000, 30, [(30, 100_000)], 5517, "normal", 1149, 6666, 0),  # rounded down
    "15 alimony": (400_000, 30, [(30, 130_000)], 2000, "normal", 7000, 9000, 0),
    "16 housing": (350_000, 30, [(30, 200_000)], 2000, "normal", 3000, 5000, 0),
    "17 unconfirmed income": (48_000, 10, [(10, 10_000)], 2000, "normal", 1800, 3800, 0),
    "18 the day after overspending": (143_000, 29, [], 2000, "normal", 2931, 4931, 0),
    "19 unplanned expense": (60_000, 20, [(20, 50_000)], 2000, "needs", 0, 2000, 30_000),
}


@pytest.mark.parametrize("case", CASES.values(), ids=CASES.keys())
def test_cases_of_the_spec(case):
    money, days, pay, e, mode, free, limit, deficit = case
    r = run(money, days, pay, e)
    assert (r.mode, r.safe_daily_minor // 100, r.limit_daily_minor // 100, r.deficit_minor // 100) == (mode, free, limit, deficit)


def test_money_before_an_advance_is_checked_on_every_day():
    """The second example of case 4: 50 000 ₸, a payment of 40 000 on day 3, an advance on day 10. The spec expected
    1 333 ₸ free by looking at the control dates only; day by day the money ends on day 6."""
    due = [2000_00] * 20
    due[2] += 40_000_00
    due[9] -= 100_000_00
    free, deficit, first = safe_daily(50_000_00, due)
    assert (free, deficit, first + 1) == (0, 8_000_00, 6)


def test_runway_counts_full_days_and_looks_past_the_horizon():
    assert run(40_000, 30, [(5, 15_000)]).runway_days == 12  # case 11: the money ends on day 13
    assert run(90_000, 30).runway_days == 45  # case 9: further than the 30 days of the horizon
    r = compute(T, 90_000_00, [10], [], [], lambda _d: Fraction(2000_00))
    assert r.horizon == "income" and r.runway_days is None


def test_payments_are_covered_by_level_and_a_small_one_is_not_lost():
    levels = {"ob_bank": 3, "ob_rent": 1, "ob_small": 3, "ob_mfo": 4}
    r = run(250_000, 30, [(2, 90_000, "ob_mfo"), (3, 80_000, "ob_bank"), (20, 150_000, "ob_rent"), (25, 30_000, "ob_small")],
            levels=levels)
    assert r.mode == "needs" and r.payments_cover_minor == 190_000_00
    assert [(x.payment.ref, x.covered) for x in r.payment_order] == [
        ("ob_rent", True), ("ob_bank", False), ("ob_small", True), ("ob_mfo", False)]


def test_a_subscription_waits_while_the_rent_is_short():
    r = run(100_000, 30, [(2, 2_000, "ob_tv"), (20, 150_000, "ob_rent")], levels={"ob_tv": 5, "ob_rent": 1})
    assert [(x.payment.ref, x.covered) for x in r.payment_order] == [("ob_rent", False), ("ob_tv", False)]


def test_food_kept_as_a_payment_is_a_need():
    r = run(100_000, 30, [(1, 60_000, "ob_food"), (10, 90_000, "ob_bank")], e=0, levels={"ob_food": 0, "ob_bank": 3})
    assert (r.mode, r.limit_daily_minor) == ("needs", 2000_00)


def test_properties_on_random_inputs():
    rnd = random.Random(7)
    for _ in range(400):
        days, e = rnd.randint(1, 35), rnd.randint(500, 6000)
        pay = [(rnd.randint(1, days), rnd.randint(1, 200_000)) for _ in range(rnd.randint(0, 6))]
        money = rnd.randint(-50_000, 600_000)
        a, b = run(money, days, pay, e), run(money + rnd.randint(1, 100_000), days, pay, e)
        assert a.limit_daily_minor >= 0 and a.safe_daily_minor >= 0 and a.deficit_minor >= 0
        assert b.limit_daily_minor >= a.limit_daily_minor and b.safe_daily_minor >= a.safe_daily_minor
        assert (a.mode == "normal") == (a.deficit_minor == 0)
        if a.mode == "normal":  # what is free is over the needs
            assert 0 <= a.limit_daily_minor - a.safe_daily_minor - e * 100 <= 100
        else:
            assert a.safe_daily_minor == 0 and a.limit_daily_minor <= e * 100
        covered = sum(x.payment.amount_minor for x in a.payment_order if x.covered)
        assert covered <= max(0, (money - e * days) * 100)


# ---- inputs, on 2026-10-20
D = date(2026, 10, 20)


@pytest.fixture()
def person(client):
    email = f"lim-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(f"{API}/auth/register", json={"email": email, "password": "secret-test-12", "name": "Тест"})
    h = {"Authorization": f"Bearer {r.cookies['session']}"}
    a = client.post(f"{API}/accounts", headers=h, json={"bank": "Kaspi Bank", "name": "Gold", "kind": "current",
                                                       "balance": 300_000, "balanceAsOf": "2026-10-19"}).json()
    with SessionLocal() as db:
        yield client, h, db, db.query(User).filter_by(email=email).one(), int(a["id"])


def op(db, u, acc, on, amount, category="food", merchant="Magnum"):
    db.add(Transaction(user_id=u.id, account_id=acc, booked_on=on, amount_minor=amount * 100, currency="KZT",
                       merchant=merchant, category_id=category, category_source="rule", needs_review=False,
                       internal=False, dedup_key=uuid.uuid4().hex))


def statement(db, u, acc, start, end):
    db.add(ImportBatch(user_id=u.id, account_id=acc, bank="Kaspi Bank", status="done", period_from=start, period_to=end))


def plan(client, h):
    return client.get(f"{API}/money-plan", headers=h).json()["plan"]


def test_needs_stated_then_history_then_minimum(person):
    client, h, db, u, acc = person
    p = plan(client, h)
    assert (p["needsSource"], p["needsDaily"], p["days"], p["horizon"]) == ("minimum", 1695, 30, "fixed")  # 50 851 ÷ 30
    for n in range(1, 21):  # 20 days with data; cafes, shopping and rent are not needs
        op(db, u, acc, D - timedelta(days=n), -3000)
        op(db, u, acc, D - timedelta(days=n), -9000, "cafe", "Coffee Boom")
    op(db, u, acc, D - timedelta(days=3), -5000, "subscriptions", "Beeline KZ")
    op(db, u, acc, D - timedelta(days=3), -9000, "subscriptions", "Netflix")
    db.commit()
    p = plan(client, h)
    assert (p["needsSource"], p["needsDaily"]) == ("history", 3250)  # (60 000 + 5 000) ÷ 20
    assert client.post(f"{API}/daily-needs", headers=h, json={"name": "Еда", "amount": 4000}).status_code == 201
    p = plan(client, h)
    assert (p["needsSource"], p["needsDaily"]) == ("stated", 4000)
    assert p["limitDaily"] - p["freeDaily"] == 4000 and p["mode"] == "normal"


def test_history_is_not_below_half_of_the_minimum(person):
    client, h, db, u, acc = person
    for n in range(1, 21):
        op(db, u, acc, D - timedelta(days=n), -100)
    db.commit()
    assert plan(client, h)["needsDaily"] == 847  # 0,5 × 50 851 ÷ 30


def test_minimum_follows_the_year():
    cfg = {k: v[0] for k, v in limit_inputs.VARIABLES.items()}
    assert round(limit_inputs.minimum_daily(cfg, date(2026, 12, 31))) == 1695_03
    assert round(limit_inputs.minimum_daily(cfg, date(2027, 1, 1))) == 1839_10
    assert limit_inputs.minimum_daily(cfg, date(2030, 1, 1)) == limit_inputs.minimum_daily(cfg, date(2027, 1, 1))


def test_a_food_payment_is_not_taken_off_twice(person):
    client, h, db, u, acc = person
    db.add(Obligation(user_id=u.id, name="Питание", kind="subscription", category_id="food", amount_minor=90_000_00,
                      day_of_month=25, confirmed=True))
    db.commit()
    p = plan(client, h)
    assert (p["needsSource"], p["needs"], p["committed"]) == ("payments", 0, 90_000)
    assert p["paymentOrder"][0]["level"] == 0


def test_overdue_debt_is_due_today_and_first_of_its_level(person):
    client, h, db, u, acc = person
    db.add(Obligation(user_id=u.id, name="Кредит", kind="credit", amount_minor=50_000_00, day_of_month=25, confirmed=True,
                      certificate_on=date(2026, 10, 10), overdue_minor=48_000_00))
    db.commit()
    p = plan(client, h)
    assert p["committed"] == 98_000 and "overdue" in p["tags"]
    assert [(x["date"], x["amount"]) for x in p["paymentOrder"]] == [("2026-10-20", 48_000), ("2026-10-25", 50_000)]


def test_foreign_payment_has_a_reserve_for_the_rate(person):
    client, h, db, u, acc = person
    o = Obligation(user_id=u.id, name="Сервер", kind="subscription", amount_minor=300_00, currency="USD", day_of_month=25,
                   confirmed=True)
    db.add(o)
    db.commit()
    s = Snapshot(db, u, D)
    assert s.sts.committed_minor == round(s.obligation_due_minor(o, "2026-10") * Fraction("1.03"))


def salary(client, h, day=10):
    assert client.post(f"{API}/income-sources", headers=h, json={"name": "Зарплата", "amount": 400_000, "dayOfMonth": day}).status_code == 201


def late_salary(client, h, db, u, acc):
    """Due on 10 October, seen in September, statements loaded to the 19th: asked about."""
    salary(client, h)
    op(db, u, acc, date(2026, 9, 10), 400_000, "income", "Зарплата")
    statement(db, u, acc, date(2026, 9, 1), date(2026, 10, 19))
    db.commit()
    return client.get(f"{API}/income-sources", headers=h).json()[0]["id"]


def answer(client, h, i, **kw):
    return client.post(f"{API}/income-sources/{i}/late", headers=h, json={"period": "2026-10-10"} | kw)


def test_a_late_salary_is_asked_about_and_never_dropped_by_the_app(person):
    client, h, db, u, acc = person
    salary(client, h)
    op(db, u, acc, date(2026, 9, 10), 400_000, "income", "Зарплата")
    db.commit()
    before = plan(client, h)
    assert before["horizon"] == "income" and before["late"] == []  # no statement after the 10th: nobody knows
    statement(db, u, acc, date(2026, 9, 1), date(2026, 10, 19))
    db.commit()
    p = plan(client, h)
    assert "income_late" in p["tags"] and [(x["name"], x["date"], x["amount"]) for x in p["late"]] == [("Зарплата", "2026-10-10", 400_000)]
    assert (p["days"], p["until"], p["limitDaily"]) == (before["days"], before["until"], before["limitDaily"])
    op(db, u, acc, date(2026, 10, 12), 400_000, "income", "Зарплата")
    db.commit()
    p = plan(client, h)
    assert p["late"] == [] and "income_late" not in p["tags"]


def test_delayed_the_limit_runs_to_the_new_date(person):
    client, h, db, u, acc = person
    i = late_salary(client, h, db, u, acc)
    for bad in ({"answer": "delayed"}, {"answer": "delayed", "until": "2026-10-20"}, {"answer": "delayed", "until": "2026-12-20"},
                {"answer": "ended", "period": "2026-10-11"}, {"answer": "ended", "period": "2026-11-10"}):
        assert answer(client, h, i, **bad).status_code == 422, bad
    assert answer(client, h, i, answer="delayed", until="2026-10-25").status_code == 200
    p = plan(client, h)
    assert (p["until"], p["days"], p["horizon"], p["late"]) == ("2026-10-24", 5, "income", [])
    assert p["odds"]["limitDaily"] == p["limitDaily"]
    assert client.get(f"{API}/radar", headers=h).status_code == 200
    op(db, u, acc, date(2026, 10, 19), 400_000, "income", "Зарплата")  # it came before the new date
    db.commit()
    assert plan(client, h)["until"] == "2026-11-09"


def test_a_new_date_that_passes_is_asked_about_again(person):
    client, h, db, u, acc = person
    i = late_salary(client, h, db, u, acc)
    for until, asked in ((D - timedelta(days=3), False), (D - timedelta(days=4), True)):
        row = db.get(IncomeSource, int(i))
        row.late_period, row.late_until = date(2026, 10, 10), until
        db.commit()
        assert bool(plan(client, h)["late"]) is asked


def test_ended_only_by_the_user(person):
    client, h, db, u, acc = person
    i = late_salary(client, h, db, u, acc)
    r = answer(client, h, i, answer="ended")
    assert r.json()["endsAt"] == "2026-09"
    p = plan(client, h)
    assert (p["horizon"], p["days"], p["late"]) == ("fixed", 30, [])


def test_the_radar_gets_the_delayed_money_on_its_new_date(person):
    client, h, db, u, acc = person
    i = late_salary(client, h, db, u, acc)
    pay(client, h, amount=350_000, dayOfMonth=28)
    answer(client, h, i, answer="delayed", until="2026-10-25")
    db.expire_all()
    r = gap_radar.build(Snapshot(db, u))
    assert r.gap is None and r.paydays[0] == date(2026, 10, 25)


def test_a_salary_never_seen_on_the_accounts_is_not_late(person):
    client, h, db, u, acc = person
    salary(client, h)
    statement(db, u, acc, date(2026, 9, 1), date(2026, 10, 19))
    db.commit()
    assert plan(client, h)["horizon"] == "income"  # it is paid to a bank that is not loaded here


def test_irregular_income_shortens_the_horizon(person):
    client, h, db, u, acc = person
    for m, v in ((5, 50_000), (6, 400_000), (7, 90_000), (8, 600_000), (9, 40_000)):
        op(db, u, acc, date(2026, m, 12), v, "income", "Заказ")
    db.commit()
    assert plan(client, h)["days"] == 14


def test_levels_by_kind_and_name():
    lv = lambda kind, name: limit_inputs.level(Obligation(name=name, kind=kind))  # noqa: E731
    assert [lv("rent", "Квартира"), lv("credit", "Ипотека Отбасы"), lv("subscription", "Алименты")] == [1, 1, 1]
    assert [lv("credit", "Автокредит"), lv("installment", "Телефон"), lv("credit", "Микрокредит"), lv("subscription", "Netflix")] == [2, 3, 4, 5]


def test_admin_cannot_break_a_variable(person):
    _c, _h, db, _u, _acc = person
    with pytest.raises(Exception):  # noqa: B017
        limit_inputs.check_variable(db, "fx.buffer", 3)
    sysvars.put(db, "fx.buffer", "много", None)
    assert limit_inputs.settings(db)["fx.buffer"] == 0.03
    db.rollback()


# ---- step 1b: dependents, alimony, a debt to a person, a credit card, a one-off expense, a windfall
def pay(client, h, **kw):
    r = client.post(f"{API}/obligations", headers=h, json={"name": "Платёж", "kind": "rent", "amount": 10_000, "dayOfMonth": 25} | kw)
    assert r.status_code == 201, r.text
    return r.json()


def test_dependents_count_only_without_a_history(person):
    client, h, db, u, acc = person
    assert client.patch(f"{API}/me", headers=h, json={"dependents": 2}).json()["dependents"] == 2
    p = plan(client, h)
    assert (p["needsSource"], p["needsDaily"], p["dependents"]) == ("minimum", 5085, 2)  # 3 × 50 851 ÷ 30
    for n in range(1, 21):
        op(db, u, acc, D - timedelta(days=n), -3000)
    db.commit()
    p = plan(client, h)
    assert (p["needsDaily"], p["dependents"]) == (3000, 0)  # the statements already have the family


def test_a_voluntary_payment_goes_first_when_money_is_short():
    items = lambda debt: [Payment(T + timedelta(days=9), 30_000_00, "Другу", "ob_f"),  # noqa: E731
                          Payment(T + timedelta(days=9), debt * 100, "Аренда", "ob_r")]
    go = lambda debt: compute(T, 120_000_00, [], [], items(debt), lambda _d: Fraction(2000_00),  # noqa: E731
                              no_income_days=10, flexible=frozenset({"ob_f"}))
    r = go(1)
    assert (r.mode, len(r.payments), r.skipped) == ("normal", 2, [])
    r = go(90_000)
    assert (r.mode, r.safe_daily_minor, [p.ref for p in r.payments], [p.name for p in r.skipped]) == (
        "normal", 1000_00, ["ob_r"], ["Другу"])
    r = go(130_000)  # still short without it: the shortage does not count the voluntary part
    assert (r.mode, r.deficit_minor) == ("needs", 30_000_00)


def test_a_private_debt_is_by_choice_and_keeps_its_amount(person):
    client, h, db, u, acc = person
    o = pay(client, h, name="Айгерим", kind="private", debtLeft=100_000, amount=30_000)
    assert o["debtLeft"] == 100_000 and plan(client, h)["committed"] == 30_000
    pay(client, h, name="Аренда", amount=240_000)
    p = plan(client, h)
    assert [x["name"] for x in p["skipped"]] == ["Айгерим"] and p["committed"] == 240_000 and p["mode"] == "normal"


def test_alimony_is_paid_first_and_the_order_can_be_changed(person):
    client, h, db, u, acc = person
    pay(client, h, name="На ребёнка", kind="alimony")
    tv = pay(client, h, name="Интернет", kind="subscription")
    level = lambda: {x["name"]: x["level"] for x in plan(client, h)["paymentOrder"]}  # noqa: E731
    assert level() == {"На ребёнка": 1, "Интернет": 5}
    assert client.patch(f"{API}/obligations/{tv['id']}", headers=h, json={"limitLevel": 1}).json()["limitLevel"] == 1
    assert level()["Интернет"] == 1
    client.patch(f"{API}/obligations/{tv['id']}", headers=h, json={"limitLevel": None})
    assert level()["Интернет"] == 5
    assert client.patch(f"{API}/obligations/{tv['id']}", headers=h, json={"limitLevel": 0}).status_code == 422


def test_received_alimony_counts_after_two_payouts_in_a_row(person):
    client, h, db, u, acc = person
    assert client.post(f"{API}/income-sources", headers=h, json={"name": "Алименты", "amount": 60_000, "dayOfMonth": 12,
                                                                 "kind": "alimony"}).status_code == 201
    op(db, u, acc, date(2026, 10, 12), 400_000, "income", "ТОО Ромашка")  # a salary is not it
    op(db, u, acc, date(2026, 9, 12), 60_000, "income", "Перевод")
    db.commit()
    p = plan(client, h)
    assert p["horizon"] == "fixed" and p["message"]["id"] == "alimony_wait"
    op(db, u, acc, date(2026, 10, 13), 60_000, "income", "Перевод")
    db.commit()
    p = plan(client, h)
    assert p["horizon"] == "income" and "alimony_wait" not in p["tags"]


def test_the_credit_limit_is_not_money(person):
    client, h, db, u, acc = person
    r = client.post(f"{API}/accounts", headers=h, json={"bank": "Kaspi Bank", "name": "Кредитка", "kind": "current",
                                                        "balance": 220_000, "balanceAsOf": "2026-10-19", "creditLimit": 250_000}).json()
    assert (r["creditLimit"], r["creditDebt"], r["availableBalance"], r["currentBalance"]) == (250_000, 30_000, 0, 220_000)
    d = client.get(f"{API}/money-plan", headers=h).json()
    assert d["liquid"] == 300_000 and d["accounts"]["total"] == 270_000  # the debt lowers the capital, not the money of today
    op(db, u, acc, D - timedelta(days=3), -50_000)
    op(db, u, int(r["id"]), D - timedelta(days=3), -40_000, "shopping", "Техника")
    db.commit()
    m = plan(client, h)["message"]
    assert m["id"] == "credit_spend" and "30 000 ₸ в долг" in m["text"]  # no more than the debt
    r = client.patch(f"{API}/accounts/{r['id']}", headers=h, json={"creditLimit": 200_000}).json()
    assert (r["creditDebt"], r["availableBalance"]) == (0, 20_000)
    assert client.patch(f"{API}/accounts/{r['id']}", headers=h, json={"creditLimit": None}).json()["availableBalance"] == 220_000


def test_a_one_off_expense_is_not_a_habit(person):
    client, h, db, u, acc = person
    for n in range(1, 21):
        op(db, u, acc, D - timedelta(days=n), -3000)
    db.commit()
    t = client.post(f"{API}/transactions", headers=h, json={"accountId": str(acc), "date": "2026-10-18", "amount": -100_000,
                                                            "merchant": "Поминки", "category": "food"}).json()
    assert plan(client, h)["needsDaily"] == 8000
    assert client.patch(f"{API}/transactions/{t['id']}", headers=h, json={"unplanned": True}).json()["unplanned"] is True
    p = plan(client, h)
    assert p["needsDaily"] == 3000 and p["message"]["id"] == "unplanned" and "100 000 ₸" in p["message"]["text"]


@pytest.fixture()
def bonus(person):
    """100 000 of own money and a bonus of 200 000 on 10 October; the cushion is full."""
    client, h, db, u, acc = person
    assert client.post(f"{API}/income-sources", headers=h, json={"name": "Зарплата", "amount": 300_000, "dayOfMonth": 25}).status_code == 201
    r = client.post(f"{API}/accounts", headers=h, json={"bank": "Kaspi Bank", "name": "Запас", "kind": "savings",
                                                        "balance": 1_000_000, "balanceAsOf": "2026-10-19"})
    op(db, u, acc, date(2026, 10, 10), 200_000, "income", "Премия")
    db.commit()
    return client, h, db, u, acc, int(r.json()["id"])


def test_a_windfall_waits_for_a_decision(bonus):
    client, h, db, u, acc, _sav = bonus
    d = client.get(f"{API}/money-plan", headers=h).json()
    w = d["plan"]["windfall"]
    assert (w["held"], w["include"], d["protected"]) == (140_000, False, 140_000)
    assert d["protected"] == sum(x["amount"] for x in d["protectedItems"])
    assert d["plan"]["message"]["id"] == "windfall" and "60 000 ₸" in d["plan"]["message"]["text"]
    less = d["plan"]["limitDaily"]
    assert client.put(f"{API}/money-plan/windfall", headers=h, json={"transactionId": w["id"], "include": True}).status_code == 200
    d = client.get(f"{API}/money-plan", headers=h).json()
    assert d["protected"] == 0 and d["plan"]["limitDaily"] > less and d["plan"]["message"]["id"] == "windfall_all"
    assert client.put(f"{API}/money-plan/windfall", headers=h, json={"transactionId": "999999", "include": True}).status_code == 404


def test_a_windfall_closes_the_shortage_first(bonus):
    client, h, db, u, acc, _sav = bonus
    pay(client, h, amount=240_000, dayOfMonth=22)
    p = plan(client, h)
    needs = p["needs"]
    assert p["mode"] == "normal" and p["windfall"]["held"] == pytest.approx(0.7 * (200_000 - (240_000 + needs - 100_000)), abs=1)


def test_a_windfall_fills_an_empty_cushion_before_the_limit(bonus):
    client, h, db, u, acc, sav = bonus
    db.get(Account, sav).balance_minor = 0
    db.commit()
    p = plan(client, h)
    cushion = 90 * p["needsDaily"]
    assert p["windfall"]["held"] == pytest.approx(cushion + 0.7 * (200_000 - cushion), abs=100)


def test_what_was_moved_to_savings_is_not_held_twice(bonus):
    client, h, db, u, acc, sav = bonus
    for a, v in ((acc, -140_000), (sav, 140_000)):
        db.add(Transaction(user_id=u.id, account_id=a, booked_on=date(2026, 10, 12), amount_minor=v * 100, currency="KZT",
                           merchant="Перевод на вклад", category_id="transfers", internal=True, dedup_key=uuid.uuid4().hex))
    db.get(Account, acc).balance_minor = 160_000_00
    db.commit()
    p = plan(client, h)
    assert p["windfall"]["held"] == 0 and p["message"] is None


def planned_income(client, h, on, amount=200_000):
    r = client.post(f"{API}/planned-payments", headers=h, json={"name": "Премия", "direction": "income", "amount": amount,
                                                              "minimum": amount, "dueOn": on, "repeat": "once", "mandatory": False})
    assert r.status_code == 201, r.text


def test_a_planned_income_counts_only_after_its_day_and_keeps_the_horizon(person):
    """300 000 on hand, no payout: 30 days from 20 October. A payment of 400 000 on day 9 (28 October)."""
    client, h, db, u, acc = person
    pay(client, h, amount=400_000, dayOfMonth=28)
    before = plan(client, h)
    assert before["deficit"] > 0
    planned_income(client, h, "2026-10-28")  # the day of the payment: the payment comes first
    same_day = plan(client, h)
    assert same_day["deficitDate"] == "2026-10-28" and same_day["days"] == before["days"]


def test_a_planned_income_before_a_payment_covers_it(person):
    client, h, db, u, acc = person
    pay(client, h, amount=400_000, dayOfMonth=28)
    before = plan(client, h)
    planned_income(client, h, "2026-10-27")
    p = plan(client, h)
    assert (p["days"], p["horizon"], p["committed"]) == (before["days"], "fixed", before["committed"])
    assert p["deficit"] == 0 and p["limitDaily"] > 0


def test_a_late_planned_income_does_not_raise_the_days_before_it(person):
    """The money until the bonus is what is on the accounts: a bonus at the end of the horizon adds nothing to it."""
    client, h, db, u, acc = person
    before = plan(client, h)
    planned_income(client, h, "2026-11-18")  # the last day of the horizon
    assert plan(client, h)["limitDaily"] == before["limitDaily"]


def test_an_overdue_planned_income_is_not_counted(person):
    client, h, db, u, acc = person
    pay(client, h, amount=400_000, dayOfMonth=28)
    before = plan(client, h)
    planned_income(client, h, "2026-10-19")
    assert plan(client, h)["deficit"] == before["deficit"]


def test_the_radar_counts_a_planned_income_once(person):
    client, h, db, u, acc = person
    pay(client, h, amount=400_000, dayOfMonth=28)
    before = client.get(f"{API}/radar", headers=h).json()
    assert before["gap"]["date"] == "2026-10-28"
    planned_income(client, h, "2026-10-27", 100_000)
    after = client.get(f"{API}/radar", headers=h).json()
    # exactly the planned money less of a shortfall on that day: added once, not twice
    assert after["gap"] is None or before["gap"]["shortfall"] - after["gap"]["shortfall"] == pytest.approx(100_000, abs=1)
