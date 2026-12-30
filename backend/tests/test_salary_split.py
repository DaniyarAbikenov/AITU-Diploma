"""«Распределить зарплату» (services/salary_split): rows, own items, the hold on the daily limit, changing a split.
Today is 2026-10-20; the next payout is on 5 November."""
from datetime import date

import pytest

from tests.conftest import API
from tests.test_proactive import _person, _plan


def ok(r):
    assert r.status_code in (200, 201), r.text
    return r.json()


def _apply(client, h, *lines, keep=False, code=200):
    r = client.post(f"{API}/assistant/plan/apply", headers=h, json={"lines": list(lines), "suggested": 0, "keep": keep})
    assert r.status_code == code, r.text
    return r


def _limit(client, h):
    p = ok(client.get(f"{API}/money-plan", headers=h))["plan"]
    return p["limitDaily"]


def _goal(client, h, name="Отпуск", target=400_000):
    ok(client.post(f"{API}/goals", headers=h, json={"name": name, "target": target, "saved": 0, "monthly": 0,
                                                           "deadline": "2027-06"}))
    return next(g["id"] for g in ok(client.get(f"{API}/goals", headers=h)) if g["name"] == name)


def _saved(client, h):
    return {g["name"]: g["saved"] for g in ok(client.get(f"{API}/goals", headers=h))}


PARENTS = {"type": "own", "name": "Родителям", "amount": 32_000}


@pytest.fixture
def person(client):
    return _person(client)


def test_own_item_and_percent_are_taken_off_the_limit_at_once(client, person):
    h, _ = person
    before, plan = _limit(client, h), _plan(client, h)
    assert plan["split"] is None and plan["canSave"] == plan["free"]
    _apply(client, h, PARENTS, {"type": "own", "name": "Одежда", "percent": 8})  # 8 % of 200 000 = 16 000
    after = _plan(client, h)
    assert after["applied"] and [(x["name"], x["amount"], x["held"]) for x in after["split"]["items"]] == [
        ("Родителям", 32_000, True), ("Одежда", 16_000, True)]
    assert after["split"]["total"] == 48_000 and after["split"]["until"] == "2026-11-04"
    assert _limit(client, h) == before - 48_000 / plan["days"]
    # the window opens again with the same money to split
    assert after["canSave"] == plan["canSave"] and after["free"] == plan["free"]
    rows = {r["name"]: (r["mode"], r["value"], r["amount"]) for r in after["rows"] if r["type"] == "own"}
    assert rows == {"Родителям": ("fixed", 32_000, 32_000), "Одежда": ("percent", 8, 16_000)}


def test_done_item_is_not_held_any_more(client, person):
    h, _ = person
    before = _limit(client, h)
    _apply(client, h, PARENTS)
    [item] = _plan(client, h)["split"]["items"]
    ok(client.post(f"{API}/assistant/plan/done", headers=h, json={"key": item["key"]}))
    assert _limit(client, h) == before
    assert _plan(client, h)["split"]["items"][0]["done"] is True
    assert client.post(f"{API}/assistant/plan/done", headers=h, json={"key": item["key"]}).status_code == 404
    # a change keeps what is done and gives a new item its own key
    _apply(client, h, {"type": "own", "name": "Одежда", "amount": 10_000})
    items = _plan(client, h)["split"]["items"]
    assert [(x["key"], x["done"]) for x in items] == [("own:1", True), ("own:2", False)]


def test_changing_a_split_moves_only_the_difference(client, person):
    h, [pid] = person
    gid = _goal(client, h)
    plan = _plan(client, h)
    _apply(client, h, {"type": "goal", "id": int(gid), "amount": 40_000}, {"type": "planned", "id": int(pid), "amount": 15_000})
    assert _saved(client, h) == {"Отпуск": 40_000, "ИПН": 15_000}
    assert _plan(client, h)["canSave"] == plan["canSave"]
    assert next(r["saved"] for r in _plan(client, h)["rows"] if r["type"] == "goal") == 0  # as before the split
    _apply(client, h, {"type": "goal", "id": int(gid), "amount": 25_000})
    assert _saved(client, h) == {"Отпуск": 25_000, "ИПН": 0}
    assert [x["name"] for x in _plan(client, h)["split"]["items"]] == ["Отпуск"]


def test_more_than_there_is_is_refused_and_nothing_is_written(client, person):
    h, _ = person
    gid = _goal(client, h)
    can = _plan(client, h)["canSave"]
    r = _apply(client, h, {"type": "goal", "id": int(gid), "amount": can}, {**PARENTS, "amount": 1}, code=422)
    assert "больше, чем свободно" in r.text
    assert _saved(client, h)["Отпуск"] == 0 and _plan(client, h)["split"] is None


def test_bad_lines(client, person):
    h, _ = person
    for line in ({"type": "own", "amount": 5}, {"type": "goal", "amount": 5}, {"type": "reserve"},
                 {"type": "reserve", "amount": 5, "percent": 5}):
        _apply(client, h, line, code=422)
    _apply(client, h, {"type": "reserve", "amount": 5}, {"type": "reserve", "amount": 5}, code=422)
    _apply(client, h, {"type": "goal", "id": 10**6, "amount": 5}, code=404)


@pytest.mark.parametrize("keep", [True, False])
def test_the_next_payout_opens_with_the_kept_rows(client, person, keep):
    from app.core.db import SessionLocal
    from app.models import AssistantMessage, SalarySplit

    h, _ = person
    _apply(client, h, {"type": "own", "name": "Родителям", "percent": 10}, keep=keep)
    with SessionLocal() as db:  # as if it was the previous payout's
        x = db.query(SalarySplit).order_by(SalarySplit.id.desc()).first()
        x.payout_on, x.until = date(2026, 10, 5), date(2026, 10, 19)
        db.query(AssistantMessage).filter_by(user_id=x.user_id).delete()
        db.commit()
    plan = _plan(client, h)
    assert plan["split"] is None and not plan["applied"]  # the period is over: nothing is held
    own = [(r["name"], r["amount"]) for r in plan["rows"] if r["type"] == "own"]
    assert own == ([("Родителям", 20_000)] if keep else [])


def test_the_notice_names_the_sum_the_window_opens_with(client, person):
    h, _ = person
    ok(client.put(f"{API}/allocation-rules", headers=h, json=[{"name": "ИПН", "kind": "tax", "mode": "percent", "value": 3}]))
    plan = _plan(client, h)
    total = sum(r["amount"] for r in plan["rows"])
    assert [r["amount"] for r in plan["rows"] if r["type"] == "own"] == [6_000]
    [m] = ok(client.get(f"{API}/assistant/messages", headers=h))["items"]
    assert m["facts"]["saved"] == total
    _apply(client, h, {"type": "own", "name": "ИПН", "percent": 3})
    assert ok(client.get(f"{API}/income-allocations", headers=h))["proposals"] == []
