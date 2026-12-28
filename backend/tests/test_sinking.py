"""Sinking funds («копилки») of yearly mandatory payments: the contribution, the limit and the radar."""
from datetime import date

from sqlalchemy import select

from app.core import calclog
from app.insights.snapshot import Snapshot
from app.models import Goal, PlannedPayment
from app.services import gap_radar, sinking
from app.services import goals as goal_svc
from tests.conftest import API
from tests.test_signals import K, w  # noqa: F401 (fixture)

TODAY = date(2026, 12, 14)


# ---- the contribution
def test_contribution_spreads_what_is_left_over_the_months_to_the_due_month():
    c = sinking.contribution(2_000_000 * K, 0, TODAY, date(2027, 9, 1))  # December … August: 9 months
    assert c.status == "saving" and c.months_left == 9 and c.monthly_minor == 223_000 * K  # 222 222 up to 1 000
    c = sinking.contribution(2_000_000 * K, 200_000 * K, TODAY, date(2027, 9, 1))
    assert c.monthly_minor == 200_000 * K and c.left_minor == 1_800_000 * K


def test_contribution_fully_funded_less_than_a_month_and_overdue():
    assert sinking.contribution(100_000 * K, 100_000 * K, TODAY, date(2027, 9, 1)) == sinking.Contribution("funded", 0, 0, 9)
    last = sinking.contribution(100_000 * K, 30_000 * K, TODAY, date(2026, 12, 28))  # due this month
    assert last.status == "last_month" and last.monthly_minor == 70_000 * K and last.months_left == 0
    late = sinking.contribution(100_000 * K, 30_000 * K, TODAY, date(2026, 11, 30))
    assert late.status == "overdue" and late.monthly_minor == 70_000 * K
    nearly = sinking.contribution(100_000 * K, 0, TODAY, date(2027, 1, 5))  # under a month, but next month
    assert nearly.status == "saving" and nearly.months_left == 1 and nearly.monthly_minor == 100_000 * K


# ---- the fund, the limit and the radar
def yearly(w, amount, due, name="Обучение", mandatory=True):  # noqa: F811
    p = PlannedPayment(user_id=w.u.id, name=name, amount_minor=amount * K, due_on=due, repeat="yearly",
                       mandatory=mandatory)
    w.db.add(p)
    w.db.flush()
    sinking.sync(w.db, w.u, TODAY)
    w.db.commit()
    return p


def fund(w, p):  # noqa: F811
    return w.db.scalar(select(Goal).where(Goal.planned_id == p.id))


def snap(w):  # noqa: F811
    w.db.commit()
    return Snapshot(w.db, w.u, TODAY)


def test_a_yearly_mandatory_payment_gets_a_fund_and_the_limit_protects_its_contribution(w, no_estimated_needs):  # noqa: F811
    w.account(balance=500_000)
    w.income(19, 300_000)
    before = snap(w).sts.safe_daily_minor
    p = yearly(w, 2_000_000, date(2027, 9, 1))
    g = fund(w, p)
    assert g.target_minor == 2_000_000 * K and g.deadline == "2027-09" and g.monthly_minor == 223_000 * K
    s = snap(w)
    assert s.sinking_reserve_minor == 223_000 * K and s.protected_minor == 223_000 * K
    assert s.sts.safe_daily_minor == (500_000 - 223_000) // 5 * K < before  # 14…18 Dec: 5 days
    goal_svc.contribute(w.db, g, 100_000 * K, TODAY)  # put aside a part this month
    assert snap(w).sinking_reserve_minor == 123_000 * K
    with calclog.collect() as lg:
        snap(w).sts  # noqa: B018
    names = [x["name"] for x in lg.last("safe_to_spend")["steps"]]
    assert "sinking_reserve" in names


def test_a_payment_inside_the_horizon_is_paid_from_the_fund_not_reserved_twice(w):  # noqa: F811
    w.account(balance=100_000)
    w.income(19, 300_000)
    p = yearly(w, 60_000, date(2026, 12, 17), name="Страховка")
    goal_svc.contribute(w.db, fund(w, p), 50_000 * K, date(2026, 11, 10))
    s = snap(w)
    assert s.sinking_reserve_minor == 0  # the payment is in the limit's own horizon
    assert s.sts.committed_minor == 10_000 * K  # only what the fund does not cover leaves the card


def test_not_mandatory_or_deleted_payment_lets_its_fund_go(w):  # noqa: F811
    p = yearly(w, 50_000, date(2027, 6, 1))
    gid = fund(w, p).id
    p.mandatory = False
    sinking.sync(w.db, w.u, TODAY)
    w.db.commit()
    assert w.db.get(Goal, gid) is None  # empty: deleted
    p.mandatory = True
    sinking.sync(w.db, w.u, TODAY)
    g = fund(w, p)
    goal_svc.contribute(w.db, g, 5_000 * K, TODAY)
    sinking.before_delete(w.db, p)
    w.db.delete(p)
    w.db.commit()
    kept = w.db.get(Goal, g.id)
    assert kept is not None and kept.planned_id is None and kept.saved_minor == 5_000 * K


def test_radar_reports_a_fund_that_will_not_be_full_in_time(w):  # noqa: F811
    w.account(balance=1_000_000)
    w.income(19, 300_000)
    p = yearly(w, 1_200_000, date(2027, 9, 1))
    g = fund(w, p)
    g.monthly_minor = 10_000 * K  # the pace is the plan until a full month of history exists
    w.db.commit()
    r = gap_radar.build(snap(w))
    assert [f["name"] for f in r.funds] == ["Обучение"]
    assert r.funds[0]["message"].startswith("Копилка «Обучение» не наберёт 1 200 000 ₸ к 1 сентября")
    sinking.sync(w.db, w.u, TODAY)  # the plan back at the required amount
    assert gap_radar.build(snap(w)).funds == []


def test_radar_calendar_takes_next_months_contribution(w, no_estimated_needs):  # noqa: F811
    w.account(balance=200_000)
    w.income(19, 100_000)
    yearly(w, 1_800_000, date(2027, 9, 1))  # 200 000 a month
    r = gap_radar.build(snap(w))
    i = (date(2027, 1, 1) - TODAY).days
    assert r.due[i] == 200_000 * K
    assert r.gap is not None and r.gap.day == date(2027, 1, 1)  # 100 000 after the payday cannot cover January's 200 000


def test_api_creates_the_fund_and_guards_it(client, new_user):
    h = new_user
    r = client.post(f"{API}/planned-payments", headers=h, json={"name": "Обучение", "amount": 2_000_000,
                                                                "dueOn": "2027-09-01", "repeat": "yearly", "mandatory": True})
    assert r.status_code == 201, r.text
    goals = client.get(f"{API}/goals", headers=h).json()
    f = next(g for g in goals if g["plannedId"] == r.json()["id"])
    assert f["target"] == 2_000_000 and f["deadline"] == "2027-09" and f["fund"]["status"] == "saving"
    assert f["fund"]["contribution"] == 182_000  # October 2026 … August 2027: 11 months, up to 1 000
    assert client.delete(f"{API}/goals/{f['id']}", headers=h).status_code == 409
    assert client.patch(f"{API}/goals/{f['id']}", headers=h, json={"target": 1}).status_code == 409
    assert client.patch(f"{API}/goals/{f['id']}", headers=h, json={"name": "Учёба"}).status_code == 200
    client.patch(f"{API}/planned-payments/{r.json()['id']}", headers=h, json={"amount": 2_200_000})
    f = next(g for g in client.get(f"{API}/goals", headers=h).json() if g["id"] == f["id"])
    assert f["target"] == 2_200_000 and f["name"] == "Учёба"
    assert client.delete(f"{API}/planned-payments/{r.json()['id']}", headers=h).status_code == 200
    assert all(g["id"] != f["id"] for g in client.get(f"{API}/goals", headers=h).json())  # empty fund is gone


def test_paying_the_yearly_payment_starts_the_next_cycle_from_zero(client, new_user):
    h = new_user
    acc = client.post(f"{API}/accounts", headers=h, json={"bank": "Kaspi Bank", "name": "Gold", "kind": "current",
                                                          "balance": 500_000, "balanceAsOf": "2026-10-19"}).json()
    p = client.post(f"{API}/planned-payments", headers=h, json={"name": "Страховка", "amount": 60_000,
                                                                "dueOn": "2026-11-15", "repeat": "yearly"}).json()
    f = next(g for g in client.get(f"{API}/goals", headers=h).json() if g["plannedId"] == p["id"])
    assert client.post(f"{API}/goals/{f['id']}/contributions", headers=h, json={"amount": 60_000, "date": "2026-10-20"}).status_code == 201
    r = client.post(f"{API}/planned-payments/{p['id']}/settle", headers=h, json={"accountId": acc["id"]})
    assert r.status_code == 200, r.text
    assert r.json()["dueOn"] == "2027-11-15"
    f = next(g for g in client.get(f"{API}/goals", headers=h).json() if g["id"] == f["id"])
    assert f["saved"] == 0 and f["deadline"] == "2027-11" and f["fund"]["contribution"] == 5_000


def test_forecast_pays_a_fund_payment_from_the_fund_and_takes_only_the_rest_from_the_pool(w, no_estimated_needs):  # noqa: F811
    from app.services.ledger import build_context

    w.account(balance=40_000)
    saving = w.account(name="Копилка", kind="savings", balance=78_000)
    p = yearly(w, 100_000, date(2027, 1, 5), name="ИПН")
    g = fund(w, p)
    g.account_id = saving.id
    w.db.commit()
    ctx = build_context(w.db, w.u, TODAY)
    assert ctx.balance == 40_000  # a goal's account is not in the pool
    assert [d.amount for d in ctx.planned if d.on == date(2027, 1, 5)] == [22_000]
    assert [d.amount for d in ctx.planned if d.on == date(2028, 1, 5)] == [100_000]  # next year in full


def test_protected_part_of_a_fund_is_the_contribution_minus_what_is_already_put_aside(w, no_estimated_needs):  # noqa: F811
    """The overview chip shows what the limit holds back: the month's contribution less what was put aside."""
    w.account(balance=140_000)
    w.income(19, 300_000)
    p = yearly(w, 1_200_000, date(2027, 12, 1))
    g = fund(w, p)
    monthly = g.monthly_minor
    goal_svc.contribute(w.db, g, 3_230 * K, TODAY)
    s = snap(w)
    # the part put aside by word still lies on the account, so it is held too: the whole contribution is out of the limit
    assert s.protected_minor == monthly
    items = dict(s.protected_items())
    assert items[f"Копилка «{g.name}»: осталось отложить"] == monthly - 3_230 * K
    assert items[f"Отложено в копилку «{g.name}»"] == 3_230 * K
