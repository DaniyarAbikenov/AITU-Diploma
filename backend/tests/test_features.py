"""Switchable functions: the server refuses what is closed, only an administrator switches, every change is a version
and a row of the journal, and nothing can lock everybody out."""
import pytest
from sqlalchemy import delete, select

from app.core.db import SessionLocal
from app.features import BY_KEY, FEATURES, PREFIX, SECTIONS
from app.models import AuditLog, SystemVariable, SystemVariableVersion
from app.services import features as svc
from app.services import sysvars
from tests.conftest import API
from tests.test_roles import person

PASSWORD = "secret-test-12"


def _wipe():
    with SessionLocal() as db:
        ids = db.scalars(select(SystemVariable.id).where(SystemVariable.key.startswith(PREFIX))).all()
        db.execute(delete(SystemVariableVersion).where(SystemVariableVersion.variable_id.in_(ids)))
        db.execute(delete(SystemVariable).where(SystemVariable.id.in_(ids)))
        db.commit()


@pytest.fixture(autouse=True)
def clean_features():
    _wipe()
    yield
    _wipe()


def row(client, admin, key):
    return next(f for f in client.get(f"{API}/admin/features", headers=admin["h"]).json() if f["key"] == key)


def switch(client, admin, key, **v):
    body = {"version": row(client, admin, key)["version"], "password": PASSWORD, **v}
    return client.put(f"{API}/admin/features/{key}", headers=admin["h"], json=body)


def test_untouched_features_work_as_the_code_says(client):
    u = person(client)
    r = client.get(f"{API}/features", headers=u["h"]).json()
    # «Мой путь» is hidden by default (XP stays in the database); the other sections are open
    assert r["overview"] == "smart" and all(r["on"][k] for k in SECTIONS if k != "section.quests")
    assert r["on"]["section.quests"] is False
    assert r["on"]["spend_strategy"] is False and r["on"]["assistant"] is True
    assert client.get(f"{API}/features/public").json() == {"announcement": None, "maintenance": None, "registration": None, "passkeys": False, "mail": False, "oauth": []}


def test_only_an_administrator_reads_and_switches(client):
    for who in (person(client), person(client, "operator"), person(client, "observer")):
        assert client.get(f"{API}/admin/features", headers=who["h"]).status_code == 403
        assert client.put(f"{API}/admin/features/assistant", headers=who["h"], json={"on": False, "version": 0}).status_code == 403
        assert client.get(f"{API}/admin/features/assistant/versions", headers=who["h"]).status_code == 403
        assert client.post(f"{API}/admin/features/assistant/rollback", headers=who["h"], json={"to": 1, "version": 0}).status_code == 403
    assert client.get(f"{API}/admin/features").status_code == 401


@pytest.mark.parametrize("key, method, path", [
    ("assistant", "GET", "/assistant"), ("savings_start", "GET", "/savings-start"), ("challenge", "GET", "/challenge"),
    ("month_story", "GET", "/stories/banner"), ("survey", "GET", "/subcategories/survey/next"),
    ("personal_inflation", "GET", "/macro/personal-inflation"), ("compare", "POST", "/plan/compare"),
    ("imports", "POST", "/imports/preview"), ("imports", "POST", "/imports")])
def test_a_closed_function_is_refused_by_the_server(client, key, method, path):
    admin, u = person(client, "admin"), person(client)
    before = client.request(method, API + path, headers=u["h"])
    assert before.status_code != 403, before.text
    assert switch(client, admin, key, on=False).status_code == 200
    r = client.request(method, API + path, headers=u["h"])
    assert r.status_code == 403 and r.json()["code"] == "feature_off"
    assert client.get(f"{API}/features", headers=u["h"]).json()["on"][key] is False


def test_a_function_for_administrators_or_chosen_people(client):
    admin, u, other = person(client, "admin"), person(client), person(client)
    assert switch(client, admin, "assistant", audience="admins").status_code == 200
    assert client.get(f"{API}/assistant", headers=u["h"]).status_code == 403
    assert client.get(f"{API}/assistant", headers=admin["h"]).status_code == 200
    assert switch(client, admin, "assistant", audience="users", users=["nobody@example.com"]).status_code == 422
    assert switch(client, admin, "assistant", audience="users", users=[]).status_code == 422
    email = client.get(f"{API}/me", headers=u["h"]).json()["email"]
    assert switch(client, admin, "assistant", audience="users", users=[email.upper()]).status_code == 200
    assert row(client, admin, "assistant")["state"]["users"] == [email]
    assert client.get(f"{API}/assistant", headers=u["h"]).status_code == 200
    assert client.get(f"{API}/assistant", headers=other["h"]).status_code == 403


def test_risky_switches_need_the_password(client):
    admin = person(client, "admin")
    r = switch(client, admin, "section.goals", on=False, password=None)
    assert r.status_code == 403 and r.json()["code"] == "password_needed"
    assert switch(client, admin, "section.goals", on=False, password="wrong-one").status_code == 422
    assert row(client, admin, "section.goals")["state"]["on"] is True
    assert switch(client, admin, "section.goals", on=False).status_code == 200


def test_the_last_section_stays(client):
    admin = person(client, "admin")
    for k in SECTIONS[1:]:
        if k == "section.quests":
            continue  # already off by default: switching it off again changes nothing
        assert switch(client, admin, k, on=False).status_code == 200
    assert switch(client, admin, SECTIONS[0], on=False).status_code == 422
    assert switch(client, admin, SECTIONS[0], audience="admins").status_code == 422


def test_versions_rollback_and_journal(client):
    admin = person(client, "admin")
    assert switch(client, admin, "assistant", on=False).status_code == 200
    assert switch(client, admin, "assistant", on=False).status_code == 409  # nothing changed
    v = client.get(f"{API}/admin/features/assistant/versions", headers=admin["h"]).json()
    assert [(x["version"], x["words"]) for x in v] == [(2, "выключено"), (1, "включено")]
    # a page opened before the change cannot overwrite it
    assert client.put(f"{API}/admin/features/assistant", headers=admin["h"], json={"on": True, "version": 0}).status_code == 409
    url = f"{API}/admin/features/assistant/rollback"
    assert client.post(url, headers=admin["h"], json={"to": 9, "version": 2}).status_code == 404
    assert client.post(url, headers=admin["h"], json={"to": 1, "version": 2}).status_code == 200
    now = row(client, admin, "assistant")
    assert now["state"]["on"] is True and now["version"] == 3 and now["isDefault"]
    with SessionLocal() as db:
        rows = db.scalars(select(AuditLog).where(AuditLog.actor_id == admin["id"], AuditLog.action.like("%feature%")).order_by(AuditLog.id)).all()
        assert [(r.action, r.detail) for r in rows] == [
            ("set_feature", "Ассистент «Спросить»: включено → выключено"),
            ("feature_rollback", "Ассистент «Спросить»: выключено → включено")]


def test_switches_are_hidden_from_the_system_variables(client):
    admin, u = person(client, "admin"), person(client)
    switch(client, admin, "assistant", on=False)
    for who in (admin, u):
        assert not [v for v in client.get(f"{API}/system/variables", headers=who["h"]).json() if v["key"].startswith(PREFIX)]
        assert client.get(f"{API}/system/variables/{PREFIX}assistant", headers=who["h"]).status_code == 404
        assert client.get(f"{API}/system/variables/{PREFIX}assistant/versions", headers=who["h"]).status_code == 404
    assert client.put(f"{API}/admin/variables/{PREFIX}assistant", headers=admin["h"], json={"value": {"on": True}}).status_code == 404


def test_maintenance_closes_the_site_for_everybody_but_administrators(client):
    admin, u = person(client, "admin"), person(client)
    assert switch(client, admin, "maintenance", on=True, text="Вернёмся в 15:00").status_code == 200
    r = client.get(f"{API}/accounts", headers=u["h"])
    assert r.status_code == 503 and r.json()["code"] == "maintenance" and r.json()["detail"] == "Вернёмся в 15:00"
    assert client.get(f"{API}/accounts", headers=admin["h"]).status_code == 200
    assert client.get(f"{API}/features/public").json()["maintenance"] == "Вернёмся в 15:00"
    email = client.get(f"{API}/me", headers=admin["h"]).json()["email"]
    assert client.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD}).status_code == 200
    assert switch(client, admin, "maintenance", on=False).status_code == 200
    assert client.get(f"{API}/accounts", headers=u["h"]).status_code == 200


def test_registration_can_be_closed(client):
    admin = person(client, "admin")
    assert switch(client, admin, "registration", on=False, text="Набор участников завершён").status_code == 200
    r = client.post(f"{API}/auth/register", json={"email": "late@example.com", "password": PASSWORD, "name": "Поздно"})
    assert r.status_code == 403 and r.json()["detail"] == "Набор участников завершён"
    assert client.get(f"{API}/features/public").json()["registration"] == "Набор участников завершён"


def test_announcement_needs_words(client):
    admin = person(client, "admin")
    assert switch(client, admin, "announcement", on=True, text="  ").status_code == 422
    assert switch(client, admin, "announcement", on=True, text="В субботу обновление").status_code == 200
    assert client.get(f"{API}/features/public").json()["announcement"] == "В субботу обновление"


def test_static_overview(client):
    admin, u = person(client, "admin"), person(client)
    assert switch(client, admin, "overview", choice="strange").status_code == 422
    assert switch(client, admin, "overview", choice="static").status_code == 200
    assert client.get(f"{API}/features", headers=u["h"]).json()["overview"] == "static"


@pytest.mark.parametrize("raw", [None, 5, "x", [], {"on": "yes"}, {"on": None, "audience": "boss", "users": "all"}])
def test_a_broken_value_falls_back_to_the_code(raw):
    for f in FEATURES:
        assert svc.clean(f, raw) == svc.default(f)


def test_nothing_sends_people_to_a_closed_section(client):
    u = person(client)
    with SessionLocal() as db:
        from app.models import User
        hidden = set(BY_KEY["section.quests"].tabs)  # «Мой путь» is off by default
        assert svc.closed_tabs(db, db.get(User, u["id"])) == hidden
        sysvars.put(db, PREFIX + "section.plan", {"on": False}, None)
        db.commit()
        assert svc.closed_tabs(db, db.get(User, u["id"])) == hidden | set(BY_KEY["section.plan"].tabs)


def test_xp_survives_hiding_the_path_and_comes_back_with_the_switch(client):
    """«Мой путь» is hidden by default, not removed: the award table is untouched and an administrator can open it again."""
    admin = person(client, "admin")
    assert client.get(f"{API}/features", headers=admin["h"]).json()["on"]["section.quests"] is False
    assert client.get(f"{API}/path", headers=admin["h"]).status_code == 200  # the data and the route are still there
    assert switch(client, admin, "section.quests", on=True).status_code == 200
    assert client.get(f"{API}/features", headers=admin["h"]).json()["on"]["section.quests"] is True
