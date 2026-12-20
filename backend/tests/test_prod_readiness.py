"""Preparation for real users: no demo data in production, the hidden admin route, per-user upload limit,
and a second pass over what one user can reach of another's data (query parameters, bodies, exports, roles)."""
import logging
import re
import uuid

import pytest
from sqlalchemy import func, select

from app.core import config
from app.core.config import as_of, settings
from app.core.db import SessionLocal
from app.insights import engine as insights_engine
from app.main import app
from app.models import AuditLog, Category, CityPrice, MacroSeries
from tests.conftest import API
from tests.test_roles import acct, person, view
from tests.test_security import PW, reg


def prod(monkeypatch):
    monkeypatch.setattr(settings, "production", True)
    monkeypatch.setattr(settings, "seed_demo", False)


# ---- production has no demo data
def test_demo_and_dev_accounts_cannot_sign_in_or_register_in_production(client, monkeypatch):
    token = client.post(f"{API}/auth/login", json={"email": "demo@zapas.kz", "password": "demo1234"}).cookies["session"]
    prod(monkeypatch)
    assert client.get(f"{API}/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401
    assert client.post(f"{API}/auth/login", json={"email": "demo@zapas.kz", "password": "demo1234"}).status_code == 401
    for email in ("demo@zapas.kz", "navigator-test@example.com", "Demo@Zapas.kz"):
        r = client.post(f"{API}/auth/register", json={"email": email, "password": PW, "name": "x"})
        assert r.status_code == 409


def test_seeds_do_nothing_in_production(monkeypatch):
    from app import dev_user, seed
    prod(monkeypatch)
    with pytest.raises(RuntimeError):
        seed.seed_demo_user(None)
    with pytest.raises(RuntimeError):
        dev_user.ensure_test_user(None)
    assert config.demo_allowed() is False


def test_reference_data_has_no_placeholder_series_in_production(monkeypatch):
    """The macro series and city prices of the seed are made-up numbers: production waits for official data."""
    from sqlalchemy import create_engine, delete
    from sqlalchemy.orm import Session

    from app.core.db import Base
    from app.seed import ensure_reference_data
    eng = create_engine("sqlite://")
    Base.metadata.create_all(eng)
    prod(monkeypatch)
    with Session(eng) as db:
        ensure_reference_data(db)
        assert db.scalar(select(func.count()).select_from(MacroSeries)) == 0
        assert db.scalar(select(func.count()).select_from(CityPrice)) == 0
        assert db.scalar(select(func.count()).select_from(Category)) > 0
        monkeypatch.setattr(settings, "production", False)
        ensure_reference_data(db)
        assert db.scalar(select(func.count()).select_from(MacroSeries)) > 0
        db.execute(delete(MacroSeries))


def test_synthetic_statement_is_not_available_in_production(client, monkeypatch):
    _, h = reg(client)
    assert client.post(f"{API}/imports", headers=h, json={"bank": "kaspi"}).status_code == 201
    prod(monkeypatch)
    r = client.post(f"{API}/imports", headers=h, json={"bank": "kaspi"})
    assert r.status_code == 404


def test_date_pins_are_ignored_in_production(monkeypatch):
    assert config.pinned_today() is not None  # tests pin the date
    prod(monkeypatch)
    assert config.pinned_today() is None


# ---- hidden admin route
HIDDEN = f"{API}/who-is-boss-4467"


def test_hidden_route_is_not_published(client):
    paths = app.openapi()["paths"]
    assert not any("who-is-boss" in p for p in paths) and "who-is-boss" not in str(app.openapi())
    assert client.get("/openapi.json").status_code == 404


def test_hidden_route_needs_sign_in_and_the_admin_role(client):
    assert client.get(HIDDEN).status_code == 401
    assert client.get(HIDDEN, headers={"Authorization": "Bearer nope"}).status_code == 401
    for role in ("user", "operator", "observer"):
        p = person(client, role)
        r = client.get(HIDDEN, headers=p["h"])
        assert r.status_code == 403, role
        assert p["email"] not in r.text
    # the path being secret is not the protection: a view-as header does not turn a user into an admin
    admin, user = person(client, "admin"), person(client)
    assert client.get(HIDDEN, headers={**user["h"], "X-View-As": str(admin["id"])}).status_code == 403


def test_hidden_route_answers_the_admin_and_logs_every_call(client, caplog):
    admin, user = person(client, "admin"), person(client)
    with caplog.at_level(logging.INFO, logger="app.hidden"):
        r = client.get(HIDDEN, headers=admin["h"])
        denied = client.get(HIDDEN, headers=user["h"])
    assert r.status_code == 200 and denied.status_code == 403
    body = r.json()
    assert body["you"] == {"id": admin["id"], "name": "p", "email": admin["email"], "role": "admin"}
    assert admin["id"] in [a["id"] for a in body["admins"]]
    assert body["system"]["environment"] == "development" and body["system"]["users"]["admin"] >= 1
    text = r.text.lower()
    assert "password" not in text and "token" not in text and settings.jwt_secret not in r.text
    with SessionLocal() as db:
        done = db.scalar(select(AuditLog.id).where(AuditLog.actor_id == admin["id"], AuditLog.action == "boss_endpoint"))
        refused = db.scalar(select(AuditLog.id).where(AuditLog.actor_id == user["id"], AuditLog.action == "boss_endpoint_denied"))
    assert done and refused
    assert any("who-is-boss: admin=" in m for m in caplog.messages) and any("refused" in m for m in caplog.messages)


def test_hidden_route_is_rate_limited(client, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit", True)
    ip = uuid.uuid4().hex
    monkeypatch.setattr("app.routers.hidden.client_ip", lambda _r: ip)
    admin = person(client, "admin")
    codes = [client.get(HIDDEN, headers=admin["h"]).status_code for _ in range(32)]
    assert codes[:30] == [200] * 30 and codes[30:] == [429, 429]


# ---- uploads are limited per person
def test_one_person_cannot_keep_the_parser_busy(client, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit", True)
    _, a = reg(client)
    _, b = reg(client)
    up = lambda h: client.post(f"{API}/imports/preview", headers=h, data={"bank": "kaspi"}, files={"file": ("x.pdf", b"%PDF-1.4 broken", "application/pdf")})  # noqa: E731
    codes = [up(a).status_code for _ in range(42)]
    assert codes[:40] == [422] * 40 and codes[40:] == [429, 429]
    assert up(b).status_code == 422  # another person is not affected


# ---- another user's data, second pass
@pytest.fixture()
def two(client):
    _, a = reg(client, "a")
    _, b = reg(client, "b")
    d = as_of().isoformat()
    acc = client.post(f"{API}/accounts", headers=a, json={"bank": "K", "name": "MARK-a", "kind": "current", "balance": 1000}).json()["id"]
    tx = client.post(f"{API}/transactions", headers=a, json={"accountId": acc, "date": d, "amount": -50, "merchant": "MARK-a"}).json()["id"]
    ob = client.post(f"{API}/obligations", headers=a, json={"name": "MARK-a", "kind": "rent", "amount": 100, "dayOfMonth": 5}).json()["id"]
    own = client.post(f"{API}/obligations", headers=b, json={"name": "MARK-b", "kind": "rent", "amount": 100, "dayOfMonth": 5}).json()["id"]
    return a, b, {"acc": acc, "tx": tx, "ob": ob, "own": own, "d": d}


def test_filters_by_foreign_ids_return_nothing(client, two):
    a, b, x = two
    for params in ({"account": x["acc"]}, {"bank": "K"}, {"q": "MARK-a"}):
        r = client.get(f"{API}/transactions", headers=b, params=params)
        assert r.status_code == 200 and r.json() == [], params
    assert client.get(f"{API}/accounts/{x['acc']}/checkpoints", headers=b).status_code == 404
    assert client.get(f"{API}/accounts/{x['acc']}/transactions", headers=b).status_code in (404, 405)


def test_own_payment_cannot_be_tied_to_a_foreign_operation(client, two):
    a, b, x = two
    for path in (f"/obligations/{x['own']}/payments/{x['tx']}/reject",):
        assert client.post(API + path, headers=b).status_code == 404
    r = client.post(f"{API}/obligations/{x['own']}/payments", headers=b, json={"transactionId": x["tx"]})
    assert r.status_code == 404 and "MARK-a" not in r.text
    assert client.get(f"{API}/transactions/{x['tx']}/history", headers=b).status_code == 404


def test_explain_with_a_foreign_object_reference_shows_nothing(client, two):
    a, b, x = two
    for number in ("obligation_amount", "reserve_days", "safe_to_spend", "debt_payoff"):
        r = client.get(f"{API}/explain/{number}", headers=b, params={"ref": x["ob"]})
        assert "MARK-a" not in r.text, number


def test_export_and_summaries_carry_only_own_rows(client, two):
    a, b, x = two
    export = client.get(f"{API}/me/export", headers=b)
    assert export.status_code == 200 and "MARK-a" not in export.text and "MARK-b" in export.text
    assert "password_hash" not in export.text
    assert "MARK-a" in client.get(f"{API}/me/export", headers=a).text


def test_view_as_is_for_staff_reads_only(client, two):
    a, b, x = two
    user, op, admin = person(client), person(client, "operator"), person(client, "admin")
    target = {"id": a["Authorization"] and client.get(f"{API}/me", headers=a).json()["id"]}
    assert client.get(f"{API}/accounts", headers={**user["h"], "X-View-As": str(target["id"])}).status_code == 403
    for staff in (op, admin):
        assert client.get(f"{API}/accounts", headers=view(staff, target)).status_code == 200
        r = client.post(f"{API}/accounts", headers=view(staff, target), json={"bank": "K", "name": "x", "kind": "current"})
        assert r.status_code == 403
        assert client.delete(f"{API}/me", headers=view(staff, target)).status_code == 403
        assert client.post(f"{API}/auth/password", headers=view(staff, target), json={"current": PW, "new": "another-good-1"}).status_code == 403
    with SessionLocal() as db:
        assert db.scalar(select(AuditLog.id).where(AuditLog.actor_id == op["id"], AuditLog.action == "view_user_data"))


def test_observer_sees_only_the_shared_account(client):
    owner, obs = person(client), person(client, "observer")
    shared, private = acct(client, owner, "Общий"), acct(client, owner, "MARK-private")
    assert client.post(f"{API}/shares", headers=owner["h"], json={"accountId": int(shared), "observerEmail": obs["email"]}).status_code == 201
    assert client.get(f"{API}/shared/accounts/{shared}/transactions", headers=obs["h"]).status_code == 200
    assert client.get(f"{API}/shared/accounts/{private}/transactions", headers=obs["h"]).status_code == 404
    assert "MARK-private" not in client.get(f"{API}/shared/accounts", headers=obs["h"]).text
    assert client.get(f"{API}/accounts", headers=obs["h"]).status_code == 403
    # another observer gets nothing from this share
    other = person(client, "observer")
    assert client.get(f"{API}/shared/accounts/{shared}/transactions", headers=other["h"]).status_code == 404


def test_every_route_with_an_id_is_in_the_other_users_object_test():
    """The hidden route is outside the OpenAPI schema, so the schema-driven tests do not see it: it has no id."""
    def routes(items):
        for r in items:  # included routers stand in app.routes as one item each
            inner = getattr(r, "original_router", None)
            yield from routes(inner.routes) if inner is not None else (r,)

    every = list(routes(app.routes))
    assert len(every) > 200  # the walk sees the real routes, not only the top level
    hidden = [r.path for r in every if getattr(r, "include_in_schema", True) is False and "{" in getattr(r, "path", "")]
    assert hidden == []


# ---- hints lead to the right place
def test_uncertain_categories_and_unpaired_transfers_open_operations_with_a_filter():
    assert insights_engine.ENTRY_TAB["K004"].startswith("transactions?") and "review=1" in insights_engine.ENTRY_TAB["K004"]
    assert insights_engine.ENTRY_TAB["K012"].startswith("transactions?") and "kind=transfers" in insights_engine.ENTRY_TAB["K012"]
    ids = {e["id"] for e in insights_engine.kb_mod.load().entries}
    assert set(insights_engine.ENTRY_TAB) <= ids
    # every target opens a view of the navigator (frontend model.ts; "calendar" is the old name of «Платежи и доходы»),
    # `#anchor` after it names a block of that view
    # (debts, reserve, scenarios, tree and macro were folded into «Платежи и доходы» and «Прогноз и решения», SoT-018)
    views = {"home", "goals", "transactions", "month", "dates", "payments", "forecast", "quests", "profile", "faq", "calendar"}
    targets = [*insights_engine.TAB.values(), *insights_engine.ENTRY_TAB.values()]
    assert all(re.split(r"[?#]", t)[0] in views for t in targets)
    assert insights_engine.TAB["deposits"] == "profile?section=finance#accounts"


# ---- what the split of a payout says about itself
def test_split_items_name_the_rule_that_set_them_aside(client):
    _, h = reg(client)
    d = as_of().isoformat()
    acc = client.post(f"{API}/accounts", headers=h, json={"bank": "K", "name": "m", "kind": "current", "balance": 100000}).json()["id"]
    client.post(f"{API}/transactions", headers=h, json={"accountId": acc, "date": d, "amount": 300000, "merchant": "Зарплата", "kind": "income_salary"})
    client.put(f"{API}/allocation-rules", headers=h, json=[{"name": "Налог", "kind": "tax", "mode": "percent", "value": 3},
                                                           {"name": "Налог ИП", "kind": "tax", "mode": "fixed", "value": 31000}])
    items = client.get(f"{API}/income-allocations", headers=h).json()["proposals"][0]["items"]
    assert [i["rule"] for i in items] == ["«Налог»: 3 % от поступления", "«Налог ИП»: фиксированно 31 000 ₸"]
    assert items[1]["amount"] == 31000
