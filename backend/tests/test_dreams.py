"""Dreams (services/dreams.py): a wish of several goals in order. "Today" is 2026-10-20 (tests/conftest.py).

Invariants: a stage's date is the goal's own date (goals.outlook) and the range's far end is the same arithmetic at a
slower pace; the dream is reached when its last stage is; deleting a dream deletes no goal; the person's words are shown
only to the owner; a goal belongs to one dream; another person's dream is a 404."""
from tests.conftest import API


def ok(r, code=200):
    assert r.status_code == code, r.text
    return r.json()


def goal(client, h, name, target, saved, monthly, deadline="2028-12"):
    ok(client.post(f"{API}/goals", headers=h, json={"name": name, "target": target, "saved": saved, "monthly": monthly,
                                                     "deadline": deadline}), 201)
    return next(g for g in ok(client.get(f"{API}/goals", headers=h)) if g["name"] == name)


def test_a_dream_orders_its_stages_and_gives_a_range(client, new_user):
    h = new_user
    a = goal(client, h, "Подушка", 300_000, 300_000, 0)
    b = goal(client, h, "Мелкие долги", 600_000, 0, 60_000)
    c = goal(client, h, "Основной долг", 1_800_000, 0, 60_000)
    d = ok(client.post(f"{API}/dreams", headers=h, json={"name": "Закрыть долг семьи", "why": "Чтобы мама не боялась звонков"}), 201)
    for g in (a, b, c):
        d = ok(client.post(f"{API}/dreams/{d['id']}/stages", headers=h, json={"goalId": g["id"]}), 201)
    assert [s["name"] for s in d["stages"]] == ["Подушка", "Мелкие долги", "Основной долг"]
    assert [s["stage"] for s in d["stages"]] == [1, 2, 3] and d["stages"][0]["reached"] and not d["reached"]
    mid, last = d["stages"][1], d["stages"][2]
    assert mid["etaFrom"] == b["projection"]["etaMonth"] and last["etaFrom"] == c["projection"]["etaMonth"]
    assert mid["etaTo"] > mid["etaFrom"] and last["etaTo"] > last["etaFrom"]  # a slower pace is a later month
    assert (d["etaFrom"], d["etaTo"]) == (last["etaFrom"], last["etaTo"])  # the dream is its last stage
    assert d["why"] == "Чтобы мама не боялась звонков"
    assert ok(client.get(f"{API}/dreams", headers=h))[0]["stages"][1]["goalId"] == b["id"]


def test_a_stage_without_a_pace_has_no_date_and_so_has_the_dream(client, new_user):
    h = new_user
    a = goal(client, h, "Без взноса", 500_000, 0, 0)
    d = ok(client.post(f"{API}/dreams", headers=h, json={"name": "Квартира"}), 201)
    d = ok(client.post(f"{API}/dreams/{d['id']}/stages", headers=h, json={"goalId": a["id"]}), 201)
    assert d["stages"][0]["etaFrom"] is None and d["etaFrom"] is None and d["etaTo"] is None


def test_deleting_a_dream_keeps_the_goals_and_a_goal_has_one_dream(client, new_user):
    h = new_user
    a = goal(client, h, "Этап", 100_000, 0, 10_000)
    d1 = ok(client.post(f"{API}/dreams", headers=h, json={"name": "Одна"}), 201)
    d2 = ok(client.post(f"{API}/dreams", headers=h, json={"name": "Другая"}), 201)
    ok(client.post(f"{API}/dreams/{d1['id']}/stages", headers=h, json={"goalId": a["id"]}), 201)
    ok(client.post(f"{API}/dreams/{d2['id']}/stages", headers=h, json={"goalId": a["id"]}), 409)
    ok(client.delete(f"{API}/dreams/{d1['id']}", headers=h))
    assert [g["name"] for g in ok(client.get(f"{API}/goals", headers=h))] == ["Этап"]
    ok(client.post(f"{API}/dreams/{d2['id']}/stages", headers=h, json={"goalId": a["id"]}), 201)  # free again
    d2 = ok(client.delete(f"{API}/dreams/{d2['id']}/stages/{a['id']}", headers=h))
    assert d2["stages"] == []


def test_a_dream_of_another_person_is_not_found(client, new_user):
    import uuid

    r = client.post(f"{API}/auth/register", json={"email": f"o-{uuid.uuid4().hex[:8]}@example.com",
                                                  "password": "secret-test-12", "name": "Другой"})
    other_user = {"Authorization": f"Bearer {r.cookies['session']}"}
    d = ok(client.post(f"{API}/dreams", headers=new_user, json={"name": "Моя"}), 201)
    for r in (client.patch(f"{API}/dreams/{d['id']}", headers=other_user, json={"name": "х"}),
              client.delete(f"{API}/dreams/{d['id']}", headers=other_user),
              client.post(f"{API}/dreams/{d['id']}/stages", headers=other_user, json={"goalId": "1"})):
        assert r.status_code == 404, r.text
    assert ok(client.get(f"{API}/dreams", headers=other_user)) == []


def test_a_step_to_the_current_stage_is_a_weekly_card_that_can_be_turned_off(client, new_user):
    h = new_user
    a = goal(client, h, "Подушка", 300_000, 300_000, 0)
    b = goal(client, h, "Мелкие долги", 600_000, 0, 60_000)
    d = ok(client.post(f"{API}/dreams", headers=h, json={"name": "Закрыть долг семьи", "why": "Секрет семьи"}), 201)
    for g in (a, b):
        ok(client.post(f"{API}/dreams/{d['id']}/stages", headers=h, json={"goalId": g["id"]}), 201)
    cards = lambda: client.get(f"{API}/insights/smart", headers=h, params={"surface": "all"}).json()  # noqa: E731
    assert not any(c["entryId"] == "K225" for c in cards())  # no step yet: no reminder
    ok(client.post(f"{API}/goals/{b['id']}/contributions", headers=h, json={"amount": 60_000, "date": "2026-10-18"}), 201)
    card = next(c for c in cards() if c["entryId"] == "K225")
    assert "этап 2 «Мелкие долги»" in card["text"] and "Секрет" not in card["text"] and card["tab"] == "goals#dreams"
    ok(client.patch(f"{API}/insights/settings", headers=h, json={"reminders": {"K225": False}}))
    assert not any(c["entryId"] == "K225" for c in cards())
