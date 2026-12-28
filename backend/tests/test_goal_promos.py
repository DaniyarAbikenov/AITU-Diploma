"""Store promotions on a goal: only for a goal whose name names a category, only inside the promotion's dates."""
import uuid

import pytest

from tests.conftest import API


@pytest.fixture()
def h(client):
    r = client.post(f"{API}/auth/register", json={"email": f"p-{uuid.uuid4().hex[:8]}@example.com", "password": "secret-test-12", "name": "Т"})
    return {"Authorization": f"Bearer {r.cookies['session']}"}


def goals(client, h, *names):
    for n in names:
        client.post(f"{API}/goals", headers=h, json={"name": n, "target": 300_000, "saved": 0, "monthly": 30_000, "deadline": "2027-06"})
    return {g["name"]: g for g in client.get(f"{API}/goals", headers=h).json()}


def test_goal_with_a_category_in_its_name_gets_active_promos_and_others_none(client, h):
    got = goals(client, h, "Стиральная машина", "Отпуск")
    promos = got["Стиральная машина"]["promos"]
    assert promos and all(p["url"].startswith("https://") and p["validTo"] and p["store"] for p in promos)
    assert [p["validTo"] for p in promos] == sorted(p["validTo"] for p in promos)
    assert got["Отпуск"]["promos"] == []
