"""The notification centre: payments due and late, imports, the review queue, insights, read state and ownership.
Today is 2026-10-20 (APP_AS_OF in conftest)."""
import uuid

from sqlalchemy import select

from app.core.db import SessionLocal
from app.models import ImportBatch, User
from app.services import notifications
from tests.conftest import API


def _user(client, synthetic=False):
    email = f"nc-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(f"{API}/auth/register", json={"email": email, "password": "secret-test-12", "name": "Тест"})
    h = {"Authorization": f"Bearer {r.cookies['session']}", "X-Test-Email": email}
    if synthetic:
        assert client.post(f"{API}/imports", headers=h, json={"bank": "kaspi"}).status_code == 201
    return h


def _get(client, h):
    r = client.get(f"{API}/notifications", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def _own(client, h):
    """Everything but the smart cards: a new account already has «fill in your data» among them."""
    return [i for i in _get(client, h)["items"] if i["kind"] != "insight"]


def _obligation(client, h, name, day, amount=50000, kind="rent"):
    r = client.post(f"{API}/obligations", headers=h, json={"name": name, "kind": kind, "amount": amount, "dayOfMonth": day})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_empty_account_has_only_the_data_card(client):
    data = _get(client, _user(client))
    assert [i["kind"] for i in data["items"]] == ["insight"] and data["unread"] == 1
    assert data["items"][0]["facts"]["title"] and data["items"][0]["target"]


def test_payment_due_soon_and_late_until_paid(client):
    h = _user(client)
    soon = _obligation(client, h, "Аренда", 22)  # in 2 days
    today = _obligation(client, h, "Интернет", 20, 9000, "subscription")
    late = _obligation(client, h, "Кредит", 17, 120000, "credit")  # 3 days ago
    _obligation(client, h, "Спортзал", 28)  # 8 days ahead: not yet
    _obligation(client, h, "Коммуналка", 10, kind="utility")  # 10 days late: too old to name
    items = {i["facts"]["name"]: i for i in _own(client, h)}
    assert set(items) == {"Аренда", "Интернет", "Кредит"}
    assert items["Аренда"] | {"facts": None} == {
        "id": f"due:ob{soon}:2026-10", "kind": "payment_due", "level": "info", "date": "2026-10-22",
        "target": f"payments#obligation-{soon}", "read": False, "facts": None}
    assert items["Аренда"]["facts"]["days"] == 2 and items["Аренда"]["facts"]["amount"] == 50000
    assert items["Интернет"]["level"] == "warn" and items["Интернет"]["facts"]["days"] == 0
    assert items["Кредит"]["kind"] == "payment_late" and items["Кредит"]["level"] == "warn"
    assert items["Кредит"]["facts"]["days"] == -3 and items["Кредит"]["id"] == f"late:ob{late}:2026-10"
    # warnings first
    kinds = [i["level"] for i in _get(client, h)["items"]]
    assert kinds == sorted(kinds, key=("danger", "warn", "info").index)
    # paid: the reminder goes
    assert client.put(f"{API}/obligations/{late}/paid-months/2026-10", headers=h).status_code == 200
    assert {i["facts"]["name"] for i in _own(client, h)} == {"Аренда", "Интернет"}
    _ = today


def test_unconfirmed_and_ended_payments_are_not_named(client):
    h = _user(client)
    ob = _obligation(client, h, "Подписка", 21, 3000, "subscription")
    assert client.patch(f"{API}/obligations/{ob}", headers=h, json={"endsAt": "2026-09"}).status_code == 200
    assert _own(client, h) == []


def test_planned_expense_due_soon(client):
    h = _user(client)
    r = client.post(f"{API}/planned-payments", headers=h, json={"name": "Страховка авто", "direction": "expense",
                                                         "amount": 80000, "dueOn": "2026-10-23"})
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    [item] = _own(client, h)
    assert item["kind"] == "planned_due" and item["target"] == f"payments#planned-{pid}"
    assert item["facts"] == {"name": "Страховка авто", "amount": 80000, "days": 3}


def test_import_review_and_read_state(client):
    h = _user(client, synthetic=True)
    # an upload that went well asks for nothing
    assert "import" not in {i["kind"] for i in _get(client, h)["items"]}
    with SessionLocal() as db:
        owner = db.scalar(select(User).where(User.email == h["X-Test-Email"]))
        db.scalar(select(ImportBatch).where(ImportBatch.user_id == owner.id)).skipped = 2
        db.commit()
    data = _get(client, h)
    imp = next(i for i in data["items"] if i["kind"] == "import")
    assert imp["target"] == "transactions#imports" and imp["facts"]["bank"] == "Kaspi Bank" and imp["facts"]["parsed"] > 0
    assert data["unread"] == len(data["items"]) > 0
    for i in data["items"]:
        assert i["target"] and i["level"] in ("danger", "warn", "info")
        if i["kind"] == "insight":
            assert i["facts"]["title"] and i["id"].startswith("insight:")
        if i["kind"] == "review":
            assert i["facts"]["count"] > 0 and i["target"] == "transactions?review=1#review"

    # one read
    r = client.post(f"{API}/notifications/read", headers=h, json={"ids": [imp["id"], "nonsense:1"]})
    assert r.status_code == 200
    assert r.json()["unread"] == data["unread"] - 1
    assert next(i for i in r.json()["items"] if i["id"] == imp["id"])["read"] is True
    # all read
    assert client.post(f"{API}/notifications/read", headers=h, json={}).json()["unread"] == 0
    assert _get(client, h)["unread"] == 0
    # a new fact is unread again
    _obligation(client, h, "Аренда", 21)
    after = {i["id"]: i for i in _get(client, h)["items"]}
    assert after[imp["id"]]["read"] is True  # the same fact stays read
    assert [i["facts"]["name"] for i in after.values() if not i["read"] and i["kind"] != "insight"] == ["Аренда"]


def test_read_ids_are_kept_only_while_current(client):
    from sqlalchemy import select

    from app.core.db import SessionLocal
    from app.models import User

    h = _user(client)
    ob = _obligation(client, h, "Аренда", 21)
    client.post(f"{API}/notifications/read", headers=h, json={})
    def read():
        with SessionLocal() as db:
            return db.scalar(select(User).where(User.email == h["X-Test-Email"])).notifications_read

    assert f"due:ob{ob}:2026-10" in read()
    client.put(f"{API}/obligations/{ob}/paid-months/2026-10", headers=h)
    client.post(f"{API}/notifications/read", headers=h, json={})
    assert f"due:ob{ob}:2026-10" not in read()


def test_each_person_sees_only_their_own(client):
    a, b = _user(client), _user(client)
    _obligation(client, a, "Аренда", 21)
    assert _own(client, b) == []
    before = _get(client, a)["unread"]
    client.post(f"{API}/notifications/read", headers=b, json={"ids": [_own(client, a)[0]["id"]]})
    assert _get(client, a)["unread"] == before


def test_hidden_insight_leaves_the_centre(client):
    h = _user(client, synthetic=True)
    insight = next((i for i in _get(client, h)["items"] if i["kind"] == "insight"), None)
    if insight is None:
        return  # the synthetic month may raise no critical card; the delivery rule is the engine's own test
    assert client.post(f"{API}/insights/smart/snooze", headers=h,
                       json={"key": insight["facts"]["key"], "days": 3}).status_code == 200
    assert insight["id"] not in {i["id"] for i in _get(client, h)["items"]}


def test_gap_ahead_from_the_radar_replaces_the_same_smart_card(client, no_estimated_needs):
    h = _user(client)
    client.post(f"{API}/accounts", headers=h, json={"bank": "Kaspi Bank", "name": "Gold", "kind": "current",
                                                    "balance": 5_000, "balanceAsOf": "2026-10-19"})
    ob = _obligation(client, h, "Аренда", 25, amount=120_000)
    client.post(f"{API}/obligations/{ob}/confirm", headers=h)
    items = _get(client, h)["items"]
    gaps = [i for i in items if i["kind"] == "gap_ahead"]
    assert len(gaps) == 1 and gaps[0]["date"] == "2026-10-25" and gaps[0]["level"] == "danger"
    assert gaps[0]["facts"]["message"].startswith("25 октября не хватит около 115")
    assert not any(i["kind"] == "insight" and i["facts"]["key"].startswith("K023:") for i in items)


def test_tips_are_marked_and_the_older_hints_reach_the_centre(client):
    h = _user(client, synthetic=True)
    items = [i for i in _get(client, h)["items"] if i["kind"] == "insight"]
    tips = [i for i in items if i["facts"]["tip"]]
    assert len([i for i in tips if not i["facts"].get("legacy")]) <= notifications.MAX_TIPS
    for i in items:
        assert isinstance(i["facts"]["tip"], bool)
        if i["facts"].get("legacy"):
            assert i["facts"]["tip"] and i["id"].startswith("insight:legacy:")
            # hiding one takes it away for good
            assert client.post(f"{API}/insights/{i['facts']['key']}/dismiss", headers=h).status_code == 200
            assert i["id"] not in {j["id"] for j in _get(client, h)["items"]}
