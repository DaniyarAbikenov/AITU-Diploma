"""Subcategories: the catalogue, the estimate, the breakdown and the survey (research/subcategories)."""
import uuid

import pytest

from app.core.db import SessionLocal
from app.domain import subcategory_estimate as est
from app.models import MerchantRegistry, MerchantSub, MerchantVote, Transaction, TxSub, User
from app.services import subcategories as svc
from tests.conftest import API

P = est.Params()


def _subs(levels=(None, None, None), medians=(150_000, 650_000, 1_200_000)):
    return [est.Sub(n, m, share, level) for n, m, share, level in
            zip(("coffee", "delivery", "restaurant"), medians, (0.5, 0.3, 0.1), levels, strict=False)]


def _ops(*amounts, fact=None):
    return [est.Op(a, fact) for a in amounts]


def test_catalog_is_valid_and_rejects_bad_entries():
    data = svc.catalog()
    assert {"cafe", "food", "transport", "subscriptions", "shopping", "leisure", "health", "housing", "education", "credit",
            "taxes", "finance", "charity"} == set(data)  # every spending category but "other"
    assert len(data["cafe"]["subcategories"]) == 6 and data["food"]["basket"] is True
    bad = {"categories": [{"key": "cars", "subcategories": []}]}
    with pytest.raises(ValueError):
        svc.validate(bad)
    twice = {"id": "cafe.x", "label": "x", "typical_share": 0.1}
    with pytest.raises(ValueError):
        svc.validate({"categories": [{"key": "cafe", "subcategories": [twice, twice]}]})


def test_shares_add_up_are_stable_and_follow_amounts_and_answers():
    ops = _ops(150_000, 160_000, 140_000, 150_000, 700_000)
    lines = est.estimate(_subs(), ops, P, seed=7)
    assert sum(x.share for x in lines) == pytest.approx(1.0) and lines[-1].sub_id == est.OTHER
    assert sum(x.amount_minor for x in lines) == pytest.approx(1_300_000, abs=4)
    assert lines == est.estimate(_subs(), ops, P, seed=7)
    assert all(x.source == "typical" and x.low <= x.share <= x.high for x in lines[:-1])
    by = {x.sub_id: x.share for x in lines}
    assert by["delivery"] > by["restaurant"]
    said = {x.sub_id: x.share for x in est.estimate(_subs((2, None, None)), ops, P, seed=7)}
    assert said["coffee"] > by["restaurant"]
    refused = est.estimate(_subs((None, -1, None)), ops, P, seed=7)
    assert refused[1].amount_minor == 0


def test_known_operations_are_facts_and_the_top_needs_grounds():
    facts = _ops(650_000, 650_000, fact="delivery")
    lines = est.estimate(_subs(), facts + _ops(150_000), P, seed=1)
    line = {x.sub_id: x for x in lines}
    assert line["delivery"].source == "data" and line["delivery"].fact_minor == 1_300_000
    assert est.top(lines, rank_stable=0.7, fact_threshold=0.7, basket=False, answers=0).sub_id == "delivery"
    typical = est.estimate(_subs(), _ops(150_000, 160_000, 900_000), P, seed=1)
    assert est.top(typical, rank_stable=0.7, fact_threshold=0.7, basket=False, answers=0) is None
    said = est.estimate(_subs((2, 1, None)), _ops(*[150_000] * 12), P, seed=1)
    assert est.top(said, rank_stable=0.7, fact_threshold=0.7, basket=False, answers=2).sub_id == "coffee"
    assert est.top(said, rank_stable=0.7, fact_threshold=0.7, basket=True, answers=1) is None
    assert est.estimate(_subs(), [], P, seed=1) == []


def _user(client):
    email = f"sub-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(f"{API}/auth/register", json={"email": email, "password": "secret-test-12", "name": "Тест"})
    return {"Authorization": f"Bearer {r.cookies['session']}"}, email


def _acc(client, h):
    r = client.post(f"{API}/accounts", headers=h, json={"bank": "Kaspi Bank", "name": "Gold", "kind": "current",
                                                       "balance": 900000, "balanceAsOf": "2026-09-01"})
    return r.json()["id"]


def _spend(client, h, acc, merchant, amount, day, category="cafe"):
    r = client.post(f"{API}/transactions", headers=h, json={"accountId": acc, "amount": -amount, "date": day,
                                                           "merchant": merchant, "category": category})
    assert r.status_code == 201, r.text
    return r.json()


def _cafe(client):
    h, email = _user(client)
    acc = _acc(client, h)
    for i in range(10):
        _spend(client, h, acc, "Уголок у дома", 1500 + i * 20, f"2026-10-{i + 1:02d}")
    ids = [_spend(client, h, acc, "Wolt", 6300, f"2026-10-{d:02d}") for d in (11, 14)]
    return h, email, acc, ids


def _breakdown(client, h, category="cafe"):
    r = client.get(f"{API}/categories/{category}/breakdown", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def test_breakdown_places_marks_and_category_change(client):
    h, email, acc, wolt = _cafe(client)
    b = _breakdown(client, h)
    assert b["ops"] == 12 and b["hasSubcategories"] and not b["answered"]
    lines = {x["subId"]: x for x in b["lines"]}
    assert lines["cafe.delivery"]["source"] == "data" and lines["cafe.delivery"]["places"] == ["Wolt"]
    assert sum(x["share"] for x in b["lines"]) + b["restShare"] == pytest.approx(1, abs=0.01)
    assert len(b["lines"]) <= 3

    assert client.put(f"{API}/merchant-subs", headers=h, json={"merchant": "Уголок у дома",
                                                             "subId": "cafe.coffee"}).status_code == 200
    b = _breakdown(client, h)
    coffee = next(x for x in b["lines"] if x["subId"] == "cafe.coffee")
    assert b["top"] == "cafe.coffee" and coffee["source"] == "data" and coffee["factShare"] == 1
    assert b["unknownOps"] == 0

    # the mark of one operation is stronger than the place, and a change of category forgets it
    tx = wolt[0]["id"]
    assert client.put(f"{API}/transactions/{tx}/sub", headers=h, json={"subId": "cafe.restaurant"}).status_code == 200
    assert "cafe.restaurant" in {x["subId"] for x in _breakdown(client, h)["lines"]}
    assert client.put(f"{API}/transactions/{tx}/sub", headers=h, json={"subId": "food.meat"}).status_code == 422
    client.patch(f"{API}/transactions/{tx}", headers=h, json={"category": "food"})
    client.patch(f"{API}/transactions/{tx}", headers=h, json={"category": "cafe"})
    with SessionLocal() as db:
        uid = db.query(User).filter(User.email == email).one().id
        assert db.query(TxSub).filter(TxSub.user_id == uid).count() == 0
        assert db.query(MerchantSub).filter(MerchantSub.user_id == uid).count() == 1
        assert not db.query(MerchantVote).filter(MerchantVote.user_id == uid, MerchantVote.category_id.like("%.%")).count()
        assert not db.query(MerchantRegistry).filter(MerchantRegistry.category_id.like("%.%")).count()


def test_a_place_without_a_name_cannot_be_bound_and_others_are_invisible(client):
    h, _, acc, wolt = _cafe(client)
    r = client.put(f"{API}/merchant-subs", headers=h, json={"merchant": "Перевод Айгерим К.", "subId": "cafe.coffee"})
    assert r.status_code == 422
    other, _ = _user(client)
    own = client.post(f"{API}/subcategories/custom", headers=h, json={"category": "cafe", "label": "Бабл-ти"})
    assert own.status_code == 201, own.text
    sub = own.json()["id"]
    assert client.patch(f"{API}/subcategories/custom/{sub}", headers=other, json={"label": "чужое"}).status_code == 404
    assert client.delete(f"{API}/subcategories/custom/{sub}", headers=other).status_code == 404
    assert client.put(f"{API}/transactions/{wolt[0]['id']}/sub", headers=other,
                      json={"subId": "cafe.coffee"}).status_code == 404
    assert _breakdown(client, other)["ops"] == 0
    assert all(i["id"] != sub for g in client.get(f"{API}/subcategories", headers=other).json()
               for i in g["subcategories"])


def test_own_subcategories_and_hiding_system_ones(client):
    h, _, acc, _ = _cafe(client)
    made = client.post(f"{API}/subcategories/custom", headers=h,
                       json={"category": "cafe", "label": "Уголок", "keywords": ["уголок"]}).json()
    assert made["custom"] and made["id"].startswith("u:")
    assert client.post(f"{API}/subcategories/custom", headers=h,
                       json={"category": "cafe", "label": "уголок"}).status_code == 409
    lines = {x["subId"]: x for x in _breakdown(client, h)["lines"]}
    assert lines[made["id"]]["source"] == "data"  # the person's keyword finds the place
    assert client.patch(f"{API}/subcategories/custom/cafe.coffee", headers=h, json={"label": "x"}).status_code == 422
    assert client.delete(f"{API}/subcategories/custom/cafe.coffee", headers=h).status_code == 422
    client.patch(f"{API}/subcategories/custom/cafe.delivery", headers=h, json={"hidden": True})
    assert "cafe.delivery" not in {x["subId"] for x in _breakdown(client, h)["lines"]}
    assert client.delete(f"{API}/subcategories/custom/{made['id']}", headers=h).status_code == 200
    assert made["id"] not in {x["subId"] for x in _breakdown(client, h)["lines"]}

    mine = client.post(f"{API}/categories", headers=h, json={"name": "Кошка"}).json()
    b = _breakdown(client, h, mine["id"])
    assert not b["hasSubcategories"] and b["lines"] == []


def test_survey_limits_and_answers_never_move_totals(client):
    h, _, acc, _ = _cafe(client)
    before = [client.get(f"{API}{p}", headers=h).json() for p in
              ("/dashboard/summary", "/forecast/balance", "/safe-to-spend")]
    card = client.get(f"{API}/subcategories/survey/next", headers=h).json()["card"]
    assert card["category"] == "cafe" and card["places"][0]["merchant"] == "Уголок у дома"
    assert {p["merchant"] for p in card["places"]} == {"Уголок у дома"}
    assert client.get(f"{API}/subcategories/survey/next?shown=3", headers=h).json()["card"] is None

    r = client.post(f"{API}/subcategories/survey/cafe/answer", headers=h, json={"choices": [
        {"subId": "cafe.coffee", "level": 2, "ticket": 1500}, {"subId": "cafe.fastfood", "level": 1}]})
    assert r.status_code == 200, r.text
    b = _breakdown(client, h)
    coffee = next(x for x in b["lines"] if x["subId"] == "cafe.coffee")
    assert b["answered"] and coffee["source"] == "answers" and coffee["ticket"] == 1500
    assert client.get(f"{API}/subcategories/survey/next", headers=h).json()["card"] is None  # one card a day

    assert client.post(f"{API}/categories/cafe/not-this", headers=h, json={"subId": "cafe.coffee"}).status_code == 200
    assert "cafe.coffee" not in {x["subId"] for x in _breakdown(client, h)["lines"]}
    after = [client.get(f"{API}{p}", headers=h).json() for p in
             ("/dashboard/summary", "/forecast/balance", "/safe-to-spend")]
    assert after == before


def test_two_skips_pause_the_category(client, monkeypatch):
    h, email, _, _ = _cafe(client)
    with SessionLocal() as db:
        user = db.query(User).filter(User.email == email).one()
        assert svc.next_category(db, user) == "cafe"
        svc.skip(db, user, "cafe")
        assert svc.next_category(db, user) is None  # not again today
        row = db.query(svc.SubcategorySkip).filter_by(user_id=user.id).one()
        row.skipped_on, row.count = row.skipped_on.replace(month=9), 1
        db.flush()
        assert svc.next_category(db, user) == "cafe"  # one skip: asked again another day
        row.count = 2
        db.flush()
        assert svc.next_category(db, user) is None  # two skips: 60 days of silence
        db.rollback()


def test_erasing_data_removes_answers(client):
    h, email, _, _ = _cafe(client)
    client.post(f"{API}/subcategories/survey/cafe/answer", headers=h,
                json={"choices": [{"subId": "cafe.coffee", "level": 2}]})
    exported = client.get(f"{API}/me/export", headers=h).json()["tables"]
    assert exported["subcategory_answers"][0]["sub_id"] == "cafe.coffee"
    with SessionLocal() as db:
        uid = db.query(User).filter(User.email == email).one().id
    assert client.delete(f"{API}/me", headers=h).status_code == 200
    with SessionLocal() as db:
        assert db.query(svc.SubcategoryAnswer).filter_by(user_id=uid).count() == 0
        assert db.query(Transaction).filter_by(user_id=uid).count() == 0


def test_the_number_explains_itself(client):
    h, _, _, _ = _cafe(client)
    r = client.get(f"{API}/explain/subcategory_breakdown?ref=cafe", headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["value"] == _breakdown(client, h)["monthly"]
    other, _ = _user(client)
    mine = client.post(f"{API}/categories", headers=h, json={"name": "Кошка"}).json()["id"]
    assert client.get(f"{API}/explain/subcategory_breakdown?ref={mine}", headers=other).status_code == 404


def test_operations_are_filtered_by_category_and_subcategory(client):
    h, _, acc, wolt = _cafe(client)
    _spend(client, h, acc, "Magnum", 4000, "2026-10-20", category="food")

    def ids(**params):
        r = client.get(f"{API}/transactions", headers=h, params=params)
        assert r.status_code == 200, r.text
        return {x["id"] for x in r.json()}

    everything = ids(category="cafe")
    assert len(everything) == 12
    delivery = ids(category="cafe", subcategory="cafe.delivery")
    assert delivery == {x["id"] for x in wolt}
    assert ids(category="cafe", subcategory="none") == everything - delivery
    assert len(ids(category="cafe", subcategory="none", limit=4)) == 4
    assert client.get(f"{API}/transactions", headers=h, params={"subcategory": "cafe.delivery"}).status_code == 422
