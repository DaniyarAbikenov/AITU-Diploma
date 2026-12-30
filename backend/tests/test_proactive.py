"""Proactive savings (research/proactive-savings): the pure arithmetic, the payday plan and the message stream.
Today is 2026-10-20 (APP_AS_OF in conftest); synthetic people only."""
import uuid

from app.services import nudges
from tests.conftest import API

M = 100  # minor units in a tenge
ARGS = dict(cushion_days=14, min_periods=3, idle_days=7, stretch_pp=5, step_pp=5, default_pct=20, floor_pct=0,
            max_pct=50)


def period(saved=30_000, free=100_000, low=200_000, end=200_000, need=5_000, **kw):
    return nudges.Period(free * M, saved * M, low * M, end * M, need * M, **kw)


def share(history):
    return nudges.suggest_share(history, **ARGS)


def test_share_of_a_short_history_is_the_default():
    assert share([period()] * 2) == nudges.Share(20, "default", 2)
    assert share([]) == nudges.Share(20, "default", 0)


def test_share_is_the_median_of_the_calm_periods():
    history = [period(saved=s, end=100_000) for s in (20_000, 25_000, 40_000)]
    assert share(history) == nudges.Share(25, "history", 3)


def test_periods_with_gaps_in_data_or_big_purchases_are_left_out():
    calm = [period(end=100_000)] * 3
    assert share(calm + [period(saved=90_000, covered=False), period(saved=0, big_oneoff=True)]).pct == 30


def test_idle_money_steps_up_and_bad_periods_step_down():
    assert share([period(end=200_000)] * 3) == nudges.Share(35, "stretch", 3)
    short = [period(low=1_000, end=1_000)] * 4
    assert share([period(end=100_000)] * 3 + short) == nudges.Share(25, "cut", 3)


def test_share_stays_within_bounds():
    assert share([period(saved=95_000, end=100_000)] * 3).pct == 50


def test_payout_step_full_partial_none():
    full = nudges.payout_step(100_000 * M, 4, 60_000 * M, 200_000 * M, 30)
    assert (full.minor, full.status) == (25_000 * M, "full")
    partial = nudges.payout_step(100_000 * M, 2, 12_500 * M, 200_000 * M, 30)
    assert (partial.minor, partial.full_minor, partial.status) == (12_000 * M, 50_000 * M, "partial")
    assert nudges.payout_step(100_000 * M, 2, 0, 200_000 * M, 30).status == "none"
    # the cap of the payout, and what was already put aside since it
    assert nudges.payout_step(100_000 * M, 1, 10**9, 200_000 * M, 30).minor == 60_000 * M
    assert nudges.payout_step(75_000 * M, 4, 10**9, 200_000 * M, 30, already_minor=25_000 * M).minor == 0


def test_payouts_until_and_heavy():
    from datetime import date

    assert nudges.payouts_until(date(2026, 10, 20), [5, 20], date(2027, 1, 20)) == 7
    assert nudges.payouts_until(date(2026, 10, 20), [], date(2027, 1, 20)) == 3
    assert nudges.is_heavy(100_000 * M, 400_000 * M, 10, 30_000 * M)
    assert not nudges.is_heavy(30_000 * M, 400_000 * M, 10, 30_000 * M)
    assert nudges.is_heavy(30_000 * M, None, 10, 30_000 * M)


def _person(client, balance=400_000, income=200_000, needs=3000, payments=(("ИПН", 100_000, "2027-01-20"),)):
    email = f"ps-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(f"{API}/auth/register", json={"email": email, "password": "secret-test-12", "name": "Тест"})
    h = {"Authorization": f"Bearer {r.cookies['session']}"}

    def post(path, body, code=(200, 201)):
        x = client.post(f"{API}{path}", headers=h, json=body)
        assert x.status_code in code, x.text
        return x.json()

    post("/accounts", {"bank": "Kaspi Bank", "name": "Карта", "kind": "current", "currency": "KZT", "balance": balance,
                       "balanceAsOf": "2026-10-20"})
    for name, day in (("Зарплата", 20), ("Аванс", 5)):
        post("/income-sources", {"name": name, "kind": "salary", "amount": income, "dayOfMonth": day})
    for i in client.get(f"{API}/income-sources", headers=h).json():
        client.patch(f"{API}/income-sources/{i['id']}", headers=h, json={"confirmed": True})
    if needs:
        post("/daily-needs", {"name": "Еда", "amount": needs, "period": "day"})
    ids = [post("/planned-payments", {"name": n, "direction": "expense", "amount": a, "dueOn": d})["id"]
           for n, a, d in payments]
    post("/transactions", {"date": "2026-10-20", "amount": income, "kind": "income_salary", "merchant": "Зарплата",
                           "accountId": client.get(f"{API}/accounts", headers=h).json()[0]["id"]})
    return h, ids


def _feed(client, h):
    r = client.get(f"{API}/assistant/messages", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def _plan(client, h):
    r = client.get(f"{API}/assistant/plan", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def test_one_digest_with_the_contribution_and_no_duplicate(client):
    h, [pid] = _person(client)
    plan = _plan(client, h)
    assert plan["status"] == "ready" and not plan["applied"], plan
    [heavy] = plan["heavy"]
    # 100 000 ₸ over the 7 payouts up to 20 January, rounded up to 1 000
    assert heavy["plannedId"] == str(pid) and heavy["payouts"] == 7 and heavy["amount"] == 15000
    assert plan["variants"]["usual"]["saved"] == 15000
    assert plan["free"] == plan["available"] - plan["mandatory"] - plan["needs"] - plan["cushion"]
    feed = _feed(client, h)
    assert [m["kind"] for m in feed["items"]] == ["payday_plan"] and feed["unread"] == 1
    assert _feed(client, h) == feed


def test_put_aside_makes_the_fund_and_the_message_acted(client):
    h, [pid] = _person(client)
    [m] = _feed(client, h)["items"]
    r = client.post(f"{API}/assistant/messages/{m['id']}/actions", headers=h,
                    json={"action": "saved", "plannedId": int(pid), "amount": 15000})
    assert r.status_code == 200, r.text
    assert r.json()["items"][0]["status"] == "acted" and r.json()["unread"] == 0
    [goal] = client.get(f"{API}/goals", headers=h).json()
    assert goal["saved"] == 15000 and goal["name"] == "ИПН"


def test_apply_twice_is_recorded_once(client):
    h, [pid] = _person(client)
    body = {"lines": [{"type": "planned", "id": int(pid), "amount": 15000}], "suggested": 15000}
    assert client.post(f"{API}/assistant/plan/apply", headers=h, json=body).status_code == 200
    assert _plan(client, h)["applied"] is True
    assert client.post(f"{API}/assistant/plan/apply", headers=h, json=body).status_code == 200
    [goal] = client.get(f"{API}/goals", headers=h).json()
    assert goal["saved"] == 15000


def test_below_the_threshold_nothing(client):
    h, _ = _person(client, payments=(("Мелочь", 20_000, "2026-12-20"),))
    assert _plan(client, h)["heavy"] == []
    assert all(m["facts"].get("heavy") == [] for m in _feed(client, h)["items"])


def test_no_free_money_means_no_savings_offer(client):
    h, _ = _person(client, balance=30_000, needs=6000)
    plan = _plan(client, h)
    assert plan["status"] == "gap" and plan["shortfall"] > 0
    assert [m for m in _feed(client, h)["items"] if m["kind"] == "payday_plan"] == []


def _income_on(client, h, due, amount=500_000):
    x = client.post(f"{API}/planned-payments", headers=h, json={
        "name": "Премия", "direction": "income", "amount": amount, "minimum": amount, "dueOn": due})
    assert x.status_code == 201, x.text


def test_planned_income_before_the_payout_is_in_the_plan(client):
    h, _ = _person(client, balance=30_000, needs=6000)
    assert _plan(client, h)["status"] == "gap"
    _income_on(client, h, "2026-10-25")
    plan = _plan(client, h)
    assert plan["status"] == "ready" and plan["free"] > 0 and plan["shortfall"] == 0


def test_the_plan_adds_up_with_an_income_still_to_come(client):
    h, _ = _person(client, balance=30_000, needs=6000)
    _income_on(client, h, "2026-10-25")
    plan = _plan(client, h)
    assert plan["coming"] == 500_000
    whole = plan["available"] + plan["coming"] - plan["mandatory"]
    assert plan["free"] == whole - plan["needs"] - plan["cushion"]
    for v in plan["variants"].values():
        assert v["living"] == whole - v["saved"]
        assert v["saved"] == 0  # the 30 000 at hand are the needs of the days before the income
        assert v["perDay"] == 5000 and v["perDayUntil"] == "2026-10-25"  # 30 000 for six days
        assert v["perDayLater"] == 41_600  # (500 000 − the cushion of 84 000) for the ten days after it
    [first, last] = plan["stages"]
    assert (first["days"], first["money"], first["needs"]) == (6, 30_000, 36_000)
    assert (last["days"], last["money"], last["needs"]) == (16, whole, plan["needs"])


def test_enough_money_at_hand_gives_one_sum_a_day(client):
    h, _ = _person(client, balance=600_000, needs=6000)
    before = _plan(client, h)["variants"]["usual"]
    assert before["perDayUntil"] is None and before["perDayLater"] is None
    _income_on(client, h, "2026-10-25", 50_000)
    plan = _plan(client, h)
    v = plan["variants"]["usual"]
    assert v["saved"] > 0 and v["perDayUntil"] is None
    assert v["perDay"] == round((v["living"] - plan["cushion"]) * 100) // 16 / 100


def test_planned_income_after_the_payout_or_only_expected_is_not_counted(client):
    h, _ = _person(client, balance=30_000, needs=6000)
    _income_on(client, h, "2027-03-01")  # beyond the horizon of this plan
    x = client.post(f"{API}/planned-payments", headers=h, json={
        "name": "Может быть", "direction": "income", "amount": 500_000, "minimum": 0, "dueOn": "2026-10-25"})
    assert x.status_code == 201, x.text  # expected, not sure: the limit does not count it either
    assert _plan(client, h)["status"] == "gap"


def test_without_needs_no_plan(client):
    h, _ = _person(client, needs=0)
    assert _plan(client, h)["status"] == "no_needs"


def test_milestones_snooze_and_off(client):
    h, [pid] = _person(client, needs=0, payments=(("Налог", 100_000, "2026-11-01"),))
    [m] = _feed(client, h)["items"]
    assert m["kind"] == "milestone" and m["facts"]["days"] == 12 and m["facts"]["left"] == 100000
    assert m["facts"]["step"] == 100000  # one payout before the day
    url = f"{API}/assistant/messages/{m['id']}/actions"
    assert client.post(url, headers=h, json={"action": "later"}).json()["items"] == []
    assert client.post(url, headers=h, json={"action": "off"}).status_code == 200
    assert _feed(client, h)["items"] == []
    assert client.get(f"{API}/goals", headers=h).json() == []


def test_switch_off_and_another_persons_message(client):
    h, _ = _person(client)
    [m] = _feed(client, h)["items"]
    other, _ = _person(client)
    assert client.post(f"{API}/assistant/messages/{m['id']}/actions", headers=other,
                       json={"action": "read"}).status_code == 404
    assert client.put(f"{API}/assistant/nudges", headers=h, json={"enabled": False}).json() == {
        "enabled": False, "items": [], "unread": 0}
    assert _plan(client, h)["status"] == "off"


def test_admin_thresholds_are_checked():
    import pytest

    from app.core.errors import ApiError

    with pytest.raises(ApiError):
        nudges.check_variable(None, "nudge.milestones_days", [0])
    with pytest.raises(ApiError):
        nudges.check_variable(None, "nudge.heavy_pct", 101)
    nudges.check_variable(None, "nudge.milestones_days", [30, 14, 7])
