"""The weekly challenge and its push reminders (services/challenge.py, services/push.py)."""
from datetime import datetime, timedelta, timezone

import pytest

from app.core.config import as_of, settings
from app.core.db import SessionLocal
from app.services import push

API = "/api/v1"
ENDPOINT = "https://fcm.googleapis.com/fcm/send/abc"


def ok(r, code=200):
    assert r.status_code == code, r.text
    return r.json()


def _account(client, h):
    return ok(client.post(f"{API}/accounts", headers=h, json={"bank": "cash", "name": "KZT", "kind": "cash",
                                                              "currency": "KZT", "balance": 500_000}), 201)["id"]


def _spend(client, h, account, days_ago, amount, category="food"):
    ok(client.post(f"{API}/transactions", headers=h, json={
        "accountId": account, "date": (as_of() - timedelta(days=days_ago)).isoformat(), "amount": -amount,
        "merchant": "Magnum", "category": category}), 201)


def test_a_limit_is_offered_from_the_usual_week_and_the_result_counts_what_was_saved(client, new_user):
    h = new_user
    acc = _account(client, h)
    assert ok(client.get(f"{API}/challenge", headers=h)) == {"current": None, "choices": []}
    for days in (3, 10, 17, 24):
        _spend(client, h, acc, days, 20_000)
    offer = ok(client.get(f"{API}/challenge", headers=h))["choices"]
    assert [(c["category"], c["usual"], c["suggested"]) for c in offer] == [("food", 20_000, 16_000)]
    started = ok(client.post(f"{API}/challenge", headers=h, json={"category": "food", "limit": 16_000}))["current"]
    assert started["spent"] == 0 and started["daysLeft"] == 7 and not started["finished"] and started["saved"] is None
    _spend(client, h, acc, 0, 5_000)
    now = ok(client.get(f"{API}/challenge", headers=h))["current"]
    assert now["spent"] == 5_000 and now["usual"] == 20_000
    assert ok(client.delete(f"{API}/challenge", headers=h))["current"] is None


def test_a_category_without_spending_is_refused(client, new_user):
    h = new_user
    r = client.post(f"{API}/challenge", headers=h, json={"category": "food", "limit": 1_000})
    assert r.status_code == 422


def test_a_finished_week_says_what_was_saved_once_its_operations_arrived(client, new_user, monkeypatch):
    from app.services import challenge

    h = new_user
    acc = _account(client, h)
    for days in (10, 17, 24, 31):
        _spend(client, h, acc, days, 20_000)
    ok(client.post(f"{API}/obligations", headers=h, json={"name": "Аренда", "kind": "rent", "amount": 60_000,
                                                          "dayOfMonth": 5}), 201)
    ok(client.post(f"{API}/daily-needs", headers=h, json={"name": "Еда", "amount": 2_000, "period": "day"}), 201)
    earlier = as_of() - timedelta(days=8)  # the challenge was started eight days ago
    monkeypatch.setattr(challenge, "as_of", lambda user=None: earlier)
    ok(client.post(f"{API}/challenge", headers=h, json={"category": "food", "limit": 16_000}))
    monkeypatch.undo()
    waiting = ok(client.get(f"{API}/challenge", headers=h))["current"]
    assert waiting["finished"] and not waiting["known"] and waiting["saved"] is None
    _spend(client, h, acc, 2, 12_000)  # the last day of the week
    done = ok(client.get(f"{API}/challenge", headers=h))["current"]
    assert done["known"] and done["saved"] == 8_000 and 1 <= done["reserveDays"] <= 2


@pytest.mark.parametrize("endpoint", ["http://fcm.googleapis.com/x", "https://example.com/push",
                                      "https://fcm.googleapis.com.evil.test/x", "https://127.0.0.1/x",
                                      "https://user@fcm.googleapis.com/x", "https://fcm.googleapis.com:8443/x"])
def test_only_push_services_are_accepted(client, new_user, endpoint):
    r = client.post(f"{API}/push/subscriptions", headers=new_user, json={"endpoint": endpoint})
    assert r.status_code == 422, r.text


def test_one_reminder_a_day_while_the_challenge_runs(client, new_user, monkeypatch):
    h = new_user
    assert ok(client.get(f"{API}/push/key", headers=h)) == {"key": None}
    monkeypatch.setattr(settings, "vapid_private_key", push.new_private_key())
    assert len(ok(client.get(f"{API}/push/key", headers=h))["key"]) > 80
    acc = _account(client, h)
    _spend(client, h, acc, 3, 20_000)
    ok(client.post(f"{API}/challenge", headers=h, json={"category": "food", "limit": 4_000}))
    ok(client.post(f"{API}/push/subscriptions", headers=h, json={"endpoint": ENDPOINT}))
    sent = []
    monkeypatch.setattr(push, "send", lambda endpoint, client: sent.append(endpoint) or 201)
    morning = datetime.combine(as_of(), datetime.min.time(), tzinfo=timezone.utc) + timedelta(hours=4)
    evening = morning + timedelta(hours=10)  # 19:00 in Almaty
    with SessionLocal() as db:
        push.remind(db, morning)
        assert ENDPOINT not in sent
        push.remind(db, evening)
        push.remind(db, evening)
        assert sent.count(ENDPOINT) == 1
    monkeypatch.setattr(push, "send", lambda endpoint, client: 410)
    with SessionLocal() as db:
        assert push.remind(db, evening + timedelta(days=1)) == 0
        from app.models import PushSubscription

        assert not db.query(PushSubscription).filter_by(endpoint=ENDPOINT).count()


def test_the_push_is_signed_and_empty(monkeypatch):
    import jwt

    monkeypatch.setattr(settings, "vapid_private_key", push.new_private_key())
    seen = {}

    class Fake:
        def post(self, url, headers):
            seen.update(url=url, headers=headers)
            return type("R", (), {"status_code": 201})()

    assert push.send(ENDPOINT, Fake()) == 201
    token = seen["headers"]["Authorization"].split("t=")[1].split(",")[0]
    claims = jwt.decode(token, options={"verify_signature": False})
    assert claims["aud"] == "https://fcm.googleapis.com" and seen["headers"]["Content-Length"] == "0"
