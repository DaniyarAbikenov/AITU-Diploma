"""The register of categories: own ones, renaming, hiding and deleting without losing history (as of 2026-10-20)."""
import uuid

from app.core.db import SessionLocal
from app.models import Category
from tests.conftest import API
from tests.test_goal_contributions import account, h  # noqa: F401


def cats(client, h):  # noqa: F811
    return {c["id"]: c for c in client.get(f"{API}/categories", headers=h).json()}


def other_user(client):
    r = client.post(f"{API}/auth/register", json={"email": f"c-{uuid.uuid4().hex[:8]}@example.com", "password": "secret-test-12", "name": "Т"})
    return {"Authorization": f"Bearer {r.cookies['session']}"}


def test_own_categories_are_private_and_names_do_not_repeat(client, h):  # noqa: F811
    r = client.post(f"{API}/categories", headers=h, json={"name": "  Дети  и школа "})
    assert r.status_code == 201
    mine = r.json()
    assert (mine["name"], mine["custom"], mine["used"]) == ("Дети и школа", True, 0)
    assert client.post(f"{API}/categories", headers=h, json={"name": "дети и школа"}).status_code == 409
    assert client.post(f"{API}/categories", headers=h, json={"name": "продукты"}).status_code == 409
    other = other_user(client)
    assert mine["id"] not in cats(client, other)
    acc = account(client, other)
    body = {"accountId": acc["id"], "date": "2026-10-19", "amount": -5, "merchant": "x", "category": mine["id"]}
    assert client.post(f"{API}/transactions", headers=other, json=body).status_code == 422
    assert client.post(f"{API}/planned-payments", headers=other, json={"name": "x", "amount": 1, "dueOn": "2026-11-01", "category": mine["id"]}).status_code == 422
    assert client.delete(f"{API}/categories/{mine['id']}", headers=other).status_code == 404


def test_a_built_in_category_is_renamed_and_hidden_for_one_user_only(client, h):  # noqa: F811
    r = client.patch(f"{API}/categories/food", headers=h, json={"name": "Еда домой", "hidden": True}).json()
    assert (r["name"], r["builtinName"], r["hidden"], r["custom"]) == ("Еда домой", "Продукты", True, False)
    assert cats(client, other_user(client))["food"]["name"] == "Продукты"
    back = client.patch(f"{API}/categories/food", headers=h, json={"name": None, "hidden": False}).json()
    assert (back["name"], back["builtinName"], back["hidden"]) == ("Продукты", None, False)
    assert client.patch(f"{API}/categories/income", headers=h, json={"hidden": True}).status_code == 422
    assert client.delete(f"{API}/categories/food", headers=h).status_code == 409


def test_deleting_moves_the_records_first(client, h):  # noqa: F811
    own = client.post(f"{API}/categories", headers=h, json={"name": "Питомец"}).json()["id"]
    acc = account(client, h)
    tx = client.post(f"{API}/transactions", headers=h, json={"accountId": acc["id"], "date": "2026-10-19", "amount": -900, "merchant": "Корм", "category": own}).json()
    client.post(f"{API}/transactions/bulk-categorize", headers=h, json={"merchant": "Корм", "category": own})
    ob = client.post(f"{API}/obligations", headers=h, json={"name": "Ветеринар", "kind": "subscription", "amount": 100, "dayOfMonth": 5, "category": own}).json()
    assert cats(client, h)[own]["used"] == 3
    url = f"{API}/categories/{own}"
    assert client.delete(url, headers=h).status_code == 409
    assert client.delete(f"{url}?moveTo={own}", headers=h).status_code == 422
    assert client.delete(f"{url}?moveTo=nothing", headers=h).status_code == 422
    assert client.delete(f"{url}?moveTo=shopping", headers=h).status_code == 200
    assert own not in cats(client, h)
    assert next(x for x in client.get(f"{API}/transactions", headers=h).json() if x["id"] == tx["id"])["categoryId"] == "shopping"
    assert next(x for x in client.get(f"{API}/obligations", headers=h).json() if x["id"] == ob["id"])["categoryId"] == "shopping"
    assert client.get(f"{API}/merchant-rules", headers=h).json()[0]["categoryId"] == "shopping"


def test_deleting_the_account_removes_own_categories(client, h):  # noqa: F811
    own = client.post(f"{API}/categories", headers=h, json={"name": "Хобби"}).json()["id"]
    client.patch(f"{API}/categories/food", headers=h, json={"name": "Еда"})
    assert client.post(f"{API}/me/delete-account", headers=h, json={"password": "secret-test-12"}).status_code == 200
    with SessionLocal() as db:
        assert db.get(Category, own) is None
