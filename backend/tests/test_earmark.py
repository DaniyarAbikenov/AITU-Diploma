"""Money set aside for a named payment is not also the calm reserve (services/earmark.py). Synthetic data only."""
from datetime import date

from app.insights.snapshot import Snapshot
from app.models import PlannedPayment
from app.services import earmark
from app.stress import service as stress
from tests.test_signals import K, T, we  # noqa: F401

JAN = date(2027, 1, 20)


def _snap(w):
    w.db.commit()
    return Snapshot(w.db, w.u, T)


def _world(we):
    we.account(name="Текущий", balance=200_000)
    dep = we.account(name="Депозит ИПН", kind="deposit", balance=600_000)
    we.planned(JAN, 120_000, name="ИПН")
    p = we.db.query(PlannedPayment).filter_by(user_id=we.u.id).one()
    return dep, p


def test_set_aside_money_leaves_the_reserve_and_the_cushion(we):
    dep, p = _world(we)
    before = _snap(we)
    days, cash = before.reserve_days(), stress.base_of(before).cash_minor
    assert before.earmarks == [] and days is not None

    p.reserved_account_id = dep.id  # the whole payment is set aside
    after = _snap(we)
    assert [(e.name, e.amount_minor) for e in after.earmarks] == [("ИПН", 120_000 * K)]
    assert after.reserve_days() < days
    assert after.savings_available_minor == before.savings_available_minor  # the balance itself is unchanged
    assert stress.base_of(after).cash_minor == cash - 120_000 * K


def test_typed_part_and_balance_cap(we):
    dep, p = _world(we)
    p.reserved_account_id, p.reserved_minor = dep.id, 50_000 * K
    assert _snap(we).earmarks[0].amount_minor == 50_000 * K
    p.reserved_minor = 900_000 * K  # more than the payment: only what is left of it counts
    assert _snap(we).earmarks[0].amount_minor == 120_000 * K
    we.planned(JAN, 700_000, name="Второй")  # two payments on one account never exceed the balance
    q = we.db.query(PlannedPayment).filter_by(name="Второй").one()
    q.reserved_account_id = dep.id
    assert sum(e.amount_minor for e in _snap(we).earmarks) == 600_000 * K


def test_a_cancelled_payment_is_not_counted(we):
    dep, p = _world(we)
    p.reserved_account_id = dep.id
    p.cancelled = True
    assert _snap(we).earmarks == []


def test_a011_asks_once_money_is_not_tied(we):
    dep, p = _world(we)
    s = we.sig("A011")
    assert s.triggered and "ИПН" in s.summary and s.evidence_ids == [f"planned:{p.id}", f"account:{dep.id}"]
    p.reserved_account_id = dep.id
    assert we.sig("A011").ready is False  # nothing left to ask about


def test_a011_stays_quiet_when_the_deposit_cannot_cover_the_payment(we):
    we.account(name="Депозит", kind="deposit", balance=50_000)
    we.planned(JAN, 120_000, name="ИПН")
    assert we.sig("A011").triggered is False


def test_api_round_trip(client, new_user):
    acc = client.post("/api/v1/accounts", headers=new_user,
                      json={"bank": "Test", "name": "Депозит", "kind": "deposit", "currency": "KZT", "balance": 500000})
    assert acc.status_code in (200, 201), acc.text
    aid = acc.json()["id"]
    r = client.post("/api/v1/planned-payments", headers=new_user,
                    json={"name": "ИПН", "amount": 100000, "dueOn": "2027-01-20", "reservedAccountId": aid, "reserved": 80000})
    assert r.status_code == 201, r.text
    assert r.json()["reservedAccountId"] == aid and r.json()["reserved"] == 80000
    pid = r.json()["id"]
    r = client.patch(f"/api/v1/planned-payments/{pid}", headers=new_user, json={"reservedAccountId": None})
    assert r.json()["reservedAccountId"] is None and r.json()["reserved"] is None
    r = client.patch(f"/api/v1/planned-payments/{pid}", headers=new_user, json={"reservedAccountId": "999999"})
    assert r.status_code == 404


def test_payday_plan_does_not_ask_again_for_set_aside_money(we):
    from app.models import IncomeSource
    from app.services import payday_plan

    cur = we.account(name="Текущий", balance=400_000)
    dep = we.account(name="Депозит ИПН", kind="deposit", balance=300_000)
    we.db.add(IncomeSource(user_id=we.u.id, name="Зарплата", amount_minor=300_000 * K, day_of_month=T.day,
                           confirmed=True))
    we.db.flush()
    we.tx(cur, T, 300_000, cat="income", merchant="Зарплата")
    we.planned(date(2026, 11, 28), 120_000, name="ИПН")
    p = we.db.query(PlannedPayment).filter_by(user_id=we.u.id).one()
    s = _snap(we)
    plan = payday_plan.build(s)
    assert plan["status"] in ("ready", "gap") and plan["heavy"], plan
    asked = plan["heavy"][0]["left"]
    assert asked == 120_000 * K and plan["heavy"][0]["saved"] == 0

    p.reserved_account_id = dep.id  # the money lies on the deposit: nothing to ask, and it stays out of «денег на счетах»
    after = payday_plan.build(_snap(we))
    assert after["heavy"][0]["saved"] == 120_000 * K and after["heavy"][0]["left"] == 0
    assert after["heavy"][0]["step"].minor == 0
    # a free deposit is spendable money: what is set aside leaves «денег на счетах», it is not asked twice
    assert after["available"] == plan["available"] - 120_000 * K

    dep.kind = "savings"  # a savings account is not in the spendable sum anyway: nothing to take out of it
    savings = payday_plan.build(_snap(we))
    assert savings["heavy"][0]["left"] == 0
    assert savings["available"] == plan["available"] - 300_000 * K


def test_set_aside_money_on_a_spendable_deposit_is_protected_and_covers_the_payment(we):
    from app.services.safe_to_spend import compute  # noqa: F401

    we.account(name="Текущий", balance=200_000)
    dep = we.account(name="Депозит ИПН", kind="deposit", balance=600_000)  # a free deposit: spendable money
    we.planned(date(2026, 10, 28), 120_000, name="ИПН")  # inside the limit's horizon: the payment itself is deducted
    p = we.db.query(PlannedPayment).filter_by(user_id=we.u.id).one()
    before = _snap(we)
    daily, protected = before.sts.safe_daily_minor, before.protected_minor
    p.reserved_account_id = dep.id
    after = _snap(we)
    assert after.protected_minor == protected + 120_000 * K
    assert ("Отложено под «ИПН»", 120_000 * K) in after.protected_items()
    assert after.sts.safe_daily_minor == daily  # the payment is covered by it: the limit is what it was
    p.due_on = date(2026, 12, 20)  # far away: the money is still not for spending, the limit does not rise
    assert _snap(we).sts.safe_daily_minor == daily
    p.reserved_account_id = None  # without the note the same far payment leaves the money in the limit
    assert _snap(we).sts.safe_daily_minor > daily


def test_a_yearly_payment_with_a_fund_counts_the_set_aside_money_as_saved(we):
    dep = we.account(name="Депозит ИПН", kind="deposit", balance=600_000)
    we.planned(date(2027, 3, 20), 120_000, name="ИПН")
    p = we.db.query(PlannedPayment).filter_by(user_id=we.u.id).one()
    p.repeat = "yearly"
    from app.services import sinking

    sinking.sync(we.db, we.u, T)
    before = _snap(we)
    assert before.sinking_funds and before.sinking_funds[0].contribution.monthly_minor > 0
    p.reserved_account_id = dep.id
    after = _snap(we)
    assert after.sinking_funds[0].contribution.monthly_minor == 0 and after.sinking_funds[0].still_this_month_minor == 0
    assert after.earmarks and after.earmarks[0].amount_minor == 120_000 * K


def _goal(we, acc, **kw):
    from app.models import Goal
    g = Goal(user_id=we.u.id, name="Квартира", target_minor=5_000_000 * K, saved_minor=0, monthly_minor=0,
             deadline="2030-01", account_id=acc.id, **kw)
    we.db.add(g)
    return g


def test_money_of_a_goal_is_not_the_calm_reserve(we):
    we.account(name="Текущий", balance=100_000)
    free = we.account(name="Накопительный", kind="savings", balance=200_000)
    goal_acc = we.account(name="Отбасы", kind="savings", balance=900_000)
    before = _snap(we)
    assert before.savings_available_minor == 1_100_000 * K and before.goals_available_minor == 0
    g = _goal(we, goal_acc)
    after = _snap(we)
    assert after.savings_available_minor == 200_000 * K  # only the free savings
    assert after.goals_available_minor == 900_000 * K  # the goal's money is shown apart
    assert after.reserve_days() < before.reserve_days()
    assert [a.id for a in after.reserve_accounts] == [free.id]
    g.is_reserve = True  # «это моя подушка»: the account stays in the reserve
    marked = _snap(we)
    assert marked.savings_available_minor == 1_100_000 * K and marked.goals_available_minor == 0
    assert marked.reserve_days() == before.reserve_days()


def test_api_marks_a_goal_as_the_reserve(client, new_user):
    acc = client.post("/api/v1/accounts", headers=new_user,
                      json={"bank": "Test", "name": "Накопительный", "kind": "savings", "currency": "KZT", "balance": 500000})
    r = client.post("/api/v1/goals", headers=new_user, json={"name": "Подушка", "target": 900000, "deadline": "2030-01",
                                                             "accountId": str(acc.json()["id"]), "isReserve": True})
    assert r.status_code == 201, r.text
    g = client.get("/api/v1/goals", headers=new_user).json()[0]
    assert g["isReserve"] is True
    g = client.patch(f"/api/v1/goals/{g['id']}", headers=new_user, json={"isReserve": False}).json()
    assert g["isReserve"] is False
