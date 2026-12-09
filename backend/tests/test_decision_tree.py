"""The decision tree after a shock: moves come from the person's resources, amounts from them or the references."""
import uuid

from tests.conftest import API


def post(client, h, path, body):
    r = client.post(f"{API}{path}", headers=h, json=body)
    assert r.status_code in (200, 201), r.text
    return r.json()


def person(client, car=True, rent=True, home=False):
    r = client.post(f"{API}/auth/register", json={"email": f"tree-{uuid.uuid4().hex[:8]}@example.com",
                                                  "password": "secret-test-12", "name": "Тест"})
    h = {"Authorization": f"Bearer {r.cookies['session']}"}
    post(client, h, "/accounts", {"bank": "Kaspi Bank", "name": "Gold", "kind": "current", "balance": 600_000, "balanceAsOf": "2026-10-19"})
    post(client, h, "/income-sources", {"name": "Зарплата", "amount": 500_000, "dayOfMonth": 5})
    if rent:
        ob = post(client, h, "/obligations", {"name": "Аренда", "kind": "rent", "amount": 150_000, "dayOfMonth": 25})
        client.post(f"{API}/obligations/{ob['id']}/confirm", headers=h)
    post(client, h, "/daily-needs", {"name": "Еда", "amount": 6000, "period": "day"})
    if car:
        post(client, h, "/assets", {"kind": "vehicle", "name": "Авто", "value": 3_000_000, "valuedOn": "2026-09-01"})
    if home:
        post(client, h, "/assets", {"kind": "property", "name": "Квартира", "value": 25_000_000, "valuedOn": "2026-09-01"})
    return h


def tree(client, h, **body):
    r = client.post(f"{API}/scenarios/tree", headers=h, json={"shockId": "cat-018", "params": {"months": 9}, **body})
    assert r.status_code == 200, r.text
    return r.json()


def walk(node):
    yield node
    for c in node["children"]:
        yield from walk(c)


def ids(out):
    return [m["id"] for m in out["moves"]]


def test_moves_come_from_resources_and_missing_amounts_are_not_invented(client):
    h = person(client)
    out = tree(client, h)
    assert ids(out) == ["move", "sell_car"]
    assert {w["id"] for w in out["waiting"]} == {"benefit", "cut", "evening", "taxi"}
    move = out["moves"][0]
    assert move["monthly"] == 150_000 and out["moves"][1]["temporary"]  # liquidity is the placeholder reference
    full = tree(client, h, tags=["free_time"], inputs={"benefit_amount": 150_000, "benefit_months": 6, "evening_amount": 70_000, "cut_amount": 50_000})
    assert ids(full) == ["benefit", "cut", "evening", "taxi", "move", "sell_car"]
    assert full["waiting"] == []


def test_a_person_without_a_car_or_rent_has_no_such_moves(client):
    out = tree(client, person(client, car=False, rent=False), tags=["free_time"])
    assert ids(out) == []
    assert out["best"] == [] and out["selected"]["money"]["with"] == out["selected"]["money"]["without"]


def test_the_tree_is_limited_and_respects_what_goes_together(client):
    h = person(client, rent=False, home=True)
    out = tree(client, h, tags=["free_time"], inputs={"evening_amount": 70_000}, depth=4)
    nodes = list(walk(out["tree"]))
    assert max(len(n["path"]) for n in nodes) <= 4
    for n in nodes:
        p = set(n["path"])
        assert not {"evening", "taxi"} <= p and not {"taxi", "sell_car"} <= p and not {"rent_out", "sell_home"} <= p
        if "rent_out" in p or "sell_home" in p:
            assert "move" in p  # an owner lives in the home: moving out comes first
        if n["status"] == "plus" and n["path"]:
            assert not n["children"]
    assert len({tuple(n["path"]) for n in nodes}) == len(nodes)


def test_best_path_status_and_the_timeline(client):
    h = person(client)
    base = tree(client, h, tags=["free_time"])
    assert base["tree"]["status"] == "gap" and base["tree"]["gapMonth"] == base["selected"]["gapWithout"]
    best = base["selected"]
    assert best["path"] == base["best"] and best["status"] != "gap"
    keeping = tree(client, h, inputs={"cut_amount": 150_000})
    assert keeping["best"] == ["cut", "move"]  # when keeping the car is enough, the sale does not win
    assert len(best["money"]["with"]) == base["horizonMonths"] + 1 and best["money"]["with"][0] == 600_000
    assert best["shock"] == {"from": 1, "to": 9}


def test_starting_a_move_later_costs_money_and_never_starts_before_it_can(client):
    h = person(client)
    early = tree(client, h, path=["move"])["selected"]
    late = tree(client, h, path=["move"], starts={"move": 5})["selected"]
    assert early["steps"][0]["start"] == 2 and late["steps"][0]["start"] == 5
    assert early["money"]["with"][-1] - late["money"]["with"][-1] == 3 * 150_000
    assert tree(client, h, path=["move"], starts={"move": 1})["selected"]["steps"][0]["start"] == 2


def test_system_variables_fill_the_benefit(client):
    from app.core.db import SessionLocal
    from app.models import SystemVariable, SystemVariableVersion
    from app.services import sysvars

    h = person(client)
    with SessionLocal() as db:
        sysvars.put(db, "benefit.unemployment", {"incomeSharePct": 40, "months": 4, "startDelayMonths": 1}, 1)
        db.commit()
    try:
        out = tree(client, h)
        b = next(m for m in out["moves"] if m["id"] == "benefit")
        assert (b["monthly"], b["months"], b["start"]) == (200_000, 4, 2)
    finally:
        with SessionLocal() as db:
            row = db.query(SystemVariable).filter(SystemVariable.key == "benefit.unemployment").one()
            db.query(SystemVariableVersion).filter(SystemVariableVersion.variable_id == row.id).delete()
            db.delete(row)
            db.commit()


def test_bad_input_is_refused(client):
    h = person(client)
    for body in ({"shockId": "cat-018", "params": {}}, {"shockId": "cat-018", "params": {"months": 3}, "inputs": {"x": 1}},
                 {"shockId": "cat-018", "params": {"months": 3}, "depth": 9}):
        assert client.post(f"{API}/scenarios/tree", headers=h, json=body).status_code == 422
    assert client.post(f"{API}/scenarios/tree", json={"shockId": "cat-018"}).status_code == 401
