"""The read-only tools of the assistant (services/assistant_tools.py, ADR-0013): only the signed-in person, only figures."""
import inspect
import json
import uuid
from datetime import timedelta

from app.core.config import as_of
from app.core.db import SessionLocal
from app.models import User
from app.services import assistant_tools as tools

API = "/api/v1"
KEYS = {"known", "mode", "until", "liquid", "runwayDays", "deficit", "limitDaily", "committed", "horizonDays",
        "chancePercent", "chanceByPlanPercent", "spendingPerDay", "plannedPerDay", "minBalance", "minDate", "firstNegative", "since", "total", "top", "category", "amount",
        "savings", "days", "historyDays", "needDays", "essentialMonth", "targetDays", "missingToTarget", "usualPerWeek", "suggestedPerWeek"}


def ok(r, code=200):
    assert r.status_code == code, r.text
    return r.json()


def person(client, balance, account_name="KZT"):
    email = f"tool-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(f"{API}/auth/register", json={"email": email, "password": "secret-test-12", "name": "Секретное Имя"})
    assert r.status_code == 201, r.text
    h = {"Authorization": f"Bearer {r.cookies['session']}"}
    acc = ok(client.post(f"{API}/accounts", headers=h, json={"bank": "cash", "name": account_name, "kind": "cash",
                                                             "currency": "KZT", "balance": balance}), 201)["id"]
    return h, acc, email


def spend(client, h, acc, days_ago, amount, merchant, category):
    ok(client.post(f"{API}/transactions", headers=h, json={
        "accountId": acc, "date": (as_of() - timedelta(days=days_ago)).isoformat(), "amount": -amount,
        "merchant": merchant, "category": category}), 201)


def run_all(email):
    with SessionLocal() as db:
        u = db.query(User).filter_by(email=email).one()
        return {name: tools.call(db, u, name) for name in tools.TOOLS}


def test_a_tool_takes_nobody_but_the_signed_in_person():
    for t in tools.TOOLS.values():
        assert list(inspect.signature(t.run).parameters) == ["db", "u"], t.name
    for d in tools.definitions():
        assert d["input_schema"]["properties"] == {}, d["name"]
    assert tools.call(None, None, "drop_table") == {"error": "unknown tool"}


def test_nothing_the_person_typed_reaches_the_model(client):
    h, acc, email = person(client, 400_000, account_name="Карта 4400123412341234")
    own = ok(client.post(f"{API}/categories", headers=h, json={"name": "Мой тайный бюджет"}), 201)["id"]
    for days in (3, 10, 17, 24):
        spend(client, h, acc, days, 20_000, "SECRET-SHOP Алматы", own)
        spend(client, h, acc, days, 7_000, "SECRET-SHOP Алматы", "food")
    got = run_all(email)
    text = json.dumps(got, ensure_ascii=False)
    for secret in ("SECRET", "4400123412341234", "Мой тайный", "Секретное", email, "tool-"):
        assert secret not in text, secret

    def keys(x):
        if isinstance(x, dict):
            for k, v in x.items():
                yield k
                yield from keys(v)
        elif isinstance(x, list):
            for v in x:
                yield from keys(v)

    assert set(keys(got)) - KEYS - set(tools.TOOLS) == set()
    assert any(c["category"] == "Своя категория" for c in got["get_month_spending"]["top"])
    assert got["get_saving_suggestion"]["known"] is True


def test_each_person_gets_their_own_figures(client):
    _, _, a = person(client, 300_000)
    _, _, b = person(client, 5_000_000)
    la, lb = (run_all(e)["get_spending_limit"] for e in (a, b))
    assert la["liquid"] == 300_000 and lb["liquid"] == 5_000_000
    assert la["limitDaily"] < lb["limitDaily"]
