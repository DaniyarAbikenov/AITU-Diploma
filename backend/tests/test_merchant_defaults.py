"""The administrator's defaults for merchants and the dashboard of disputed ones (routers/merchant_defaults.py).

Invariants:
- a merchant is listed when at least 5 people chose another category than the default and they are 30 % or more;
- the list holds counters only: no person, amount or date;
- the administrator's category beats the catalog and the votes as the default, never a person's own rule;
- a decision leaves the open list, can be revoked, and only an administrator reads or writes it."""
from app.services import merchant_hints as mh
from tests.conftest import API
from tests.test_admin_tools import person as staff
from tests.test_merchant_hints import load, op_of, person, shop, vote


def listed(client, admin, status="open"):
    r = client.get(f"{API}/admin/merchant-defaults", headers=admin["h"], params={"status": status})
    assert r.status_code == 200, r.text
    return r.json()


def mine(rows, merchant):
    return next((r for r in rows if r["key"] == mh.key(merchant)), None)


def test_four_who_disagree_are_not_listed_five_are(client):
    admin, m = staff(client, "admin"), shop()
    for _ in range(6):
        vote(client, m, "food")
    for _ in range(4):
        vote(client, m, "cafe")  # the default is what most chose: food
    assert mine(listed(client, admin), m) is None
    vote(client, m, "cafe")
    row = mine(listed(client, admin), m)
    assert row["defaultId"] == "food" and row["defaultFrom"] == "people"
    assert (row["people"], row["disagree"]) == (11, 5)
    assert {c["categoryId"]: c["people"] for c in row["choices"]} == {"food": 6, "cafe": 5}


def test_a_small_share_is_not_listed(client):
    admin, m = staff(client, "admin"), shop()
    for _ in range(20):
        vote(client, m, "food")
    for _ in range(5):
        vote(client, m, "cafe")  # 5 of 25 is 20 %
    assert mine(listed(client, admin), m) is None


def test_the_seeded_category_is_the_default_people_are_measured_against(client):
    admin = staff(client, "admin")
    k = next(k for k, c in mh.SEED.items() if c == "cafe")
    for _ in range(6):
        vote(client, k, "shopping")
    row = next(r for r in listed(client, admin) if r["key"] == mh.key(k))
    assert row["defaultId"] == "cafe" and row["defaultFrom"] == "catalog" and row["disagree"] == 6


def test_set_leaves_the_open_list_and_is_the_default_for_everyone(client):
    admin, m = staff(client, "admin"), shop()
    for _ in range(6):
        vote(client, m, "food")
    for _ in range(5):
        vote(client, m, "cafe")
    r = client.put(f"{API}/admin/merchant-defaults/{mh.key(m)}", headers=admin["h"], json={"categoryId": "cafe"})
    assert r.status_code == 200 and r.json()["decision"] == "set" and r.json()["defaultId"] == "cafe"
    assert mine(listed(client, admin), m) is None
    assert mine(listed(client, admin, "decided"), m)["defaultName"] == "Кафе и доставка"
    h, email = person(client)
    load(email, [(4, -900, m)])
    t = op_of(client, h, m)
    assert t["categoryId"] == "cafe" and not t["needsReview"]  # the import applied the decision


def test_keep_confirms_the_default_and_revoke_returns_the_merchant(client):
    admin, m = staff(client, "admin"), shop()
    for _ in range(6):
        vote(client, m, "food")
    for _ in range(5):
        vote(client, m, "cafe")
    r = client.put(f"{API}/admin/merchant-defaults/{mh.key(m)}", headers=admin["h"], json={})
    assert r.json()["decision"] == "keep" and r.json()["defaultId"] == "food"
    assert mine(listed(client, admin), m) is None
    assert client.delete(f"{API}/admin/merchant-defaults/{mh.key(m)}", headers=admin["h"]).status_code == 200
    assert mine(listed(client, admin), m) is not None
    assert client.delete(f"{API}/admin/merchant-defaults/{mh.key(m)}", headers=admin["h"]).status_code == 404


def test_the_decision_is_a_hint_in_the_review_queue_when_the_dictionary_is_silent(client):
    admin, m = staff(client, "admin"), shop()
    for _ in range(5):
        vote(client, m, "food")
    for _ in range(5):
        vote(client, m, "cafe")
    client.put(f"{API}/admin/merchant-defaults/{mh.key(m)}", headers=admin["h"], json={"categoryId": "leisure"})
    h, email = person(client)
    load(email, [(4, -900, m)])
    t = op_of(client, h, m)
    assert t["categoryId"] == "leisure" and not t["needsReview"]


def test_bad_input_and_access(client):
    admin, user, m = staff(client, "admin"), staff(client), shop()
    for _ in range(5):
        vote(client, m, "food")
    k = mh.key(m)
    assert client.put(f"{API}/admin/merchant-defaults/{k}", headers=admin["h"], json={"categoryId": "income"}).status_code == 422
    assert client.put(f"{API}/admin/merchant-defaults/no-such-merchant", headers=admin["h"], json={}).status_code == 404
    for call in (lambda h: client.get(f"{API}/admin/merchant-defaults", headers=h),
                 lambda h: client.put(f"{API}/admin/merchant-defaults/{k}", headers=h, json={}),
                 lambda h: client.delete(f"{API}/admin/merchant-defaults/{k}", headers=h)):
        assert call(user["h"]).status_code == 403
        assert call({}).status_code in (401, 403)


def test_the_list_holds_counters_only(client):
    admin, m = staff(client, "admin"), shop()
    for _ in range(6):
        vote(client, m, "food")
    for _ in range(5):
        vote(client, m, "cafe")
    row = mine(listed(client, admin), m)
    assert set(row) == {"key", "defaultId", "defaultName", "defaultFrom", "decision", "people", "disagree",
                        "disagreeShare", "choices", "decidedAt"}
    assert set(row["choices"][0]) == {"categoryId", "name", "people"}
