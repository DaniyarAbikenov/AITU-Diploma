"""Prices from people (services/people_prices.py): no store; one entry per person, city and item; a single entry is seen
only by its author; the shared median needs several different people and drops typos; the official price stays apart."""
import uuid
from datetime import date

from app.core.db import SessionLocal
from app.models import CityPrice
from tests.conftest import API


def person(client):
    r = client.post(f"{API}/auth/register", json={"email": f"p-{uuid.uuid4().hex[:8]}@example.com",
                                                  "password": "secret-test-12", "name": "Тест"})
    return {"Authorization": f"Bearer {r.cookies['session']}"}


def row(client, h, city, item="Молоко 2,5%"):
    r = client.get(f"{API}/prices", headers=h, params={"city": city})
    assert r.status_code == 200, r.text
    return next(x for x in r.json()["rows"] if x["item"] == item)


def give(client, h, city, price, item="Молоко 2,5%"):
    r = client.put(f"{API}/prices", headers=h, json={"city": city, "item": item, "price": price})
    assert r.status_code == 200, r.text


def test_a_single_entry_is_only_the_authors_and_the_median_needs_three_people(client):
    city = f"Город-{uuid.uuid4().hex[:6]}"
    a, b, c, d = (person(client) for _ in range(4))
    give(client, a, city, 500)
    assert row(client, a, city)["mine"] == 500 and row(client, a, city)["people"] is None
    assert row(client, b, city)["mine"] is None and row(client, b, city)["peopleCount"] == 1
    give(client, b, city, 520)
    give(client, c, city, 540)
    r = row(client, d, city)
    assert r["people"] == 520 and r["peopleCount"] == 3 and r["mine"] is None
    give(client, a, city, 600)  # a new entry replaces the old one, it does not add a person
    r = row(client, d, city)
    assert r["peopleCount"] == 3 and r["people"] == 540


def test_a_typo_is_left_out_of_the_shared_median_but_stays_the_authors(client):
    city = f"Город-{uuid.uuid4().hex[:6]}"
    with SessionLocal() as db:
        db.add(CityPrice(city=city, item="Молоко 2,5%", unit="л", price=500, change=0, as_of=date(2026, 10, 1),
                         source="stat.gov.kz"))
        db.commit()
    hs = [person(client) for _ in range(5)]
    for h, v in zip(hs, (480, 500, 520, 530, 50000), strict=True):
        give(client, h, city, v)
    r = row(client, hs[0], city)
    assert r["official"] == 500 and r["peopleCount"] == 5 and r["people"] == 510  # 480, 500, 520, 530
    assert row(client, hs[4], city)["mine"] == 50000


def test_delete_own_entry_and_unknown_item_is_refused(client):
    city = f"Город-{uuid.uuid4().hex[:6]}"
    h = person(client)
    give(client, h, city, 500)
    r = client.delete(f"{API}/prices", headers=h, params={"city": city, "item": "Молоко 2,5%"})
    assert r.status_code == 200 and row(client, h, city)["mine"] is None
    bad = client.put(f"{API}/prices", headers=h, json={"city": city, "item": "Золото", "price": 5})
    assert bad.status_code == 422
