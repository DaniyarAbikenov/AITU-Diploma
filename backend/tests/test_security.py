"""Attacks by synthetic users. Every fix of the security review has a test here."""
import io
import os
import re
import subprocess
import sys
import threading
import time
import uuid

import jwt
import pytest
from sqlalchemy import select

from app.core import config
from app.core.config import as_of, settings
from app.core.db import SessionLocal
from app.main import app
from app.models import (
    Account,
    AssistantMessage,
    AuthSession,
    ImportBatch,
    SpendTarget,
    StatementLink,
    TransferRequest,
    User,
)
from app.parsers import sandbox
from tests.conftest import API

PW = "secret-test-12"


def reg(client, name="u"):
    email = f"{name}-{uuid.uuid4().hex[:10]}@example.com"
    r = client.post(f"{API}/auth/register", json={"email": email, "password": PW, "name": name})
    assert r.status_code == 201, r.text
    return email, {"Authorization": f"Bearer {r.cookies['session']}"}


@pytest.fixture()
def limits(monkeypatch):
    monkeypatch.setattr(settings, "rate_limit", True)
    ip = uuid.uuid4().hex  # an address of its own for every test
    monkeypatch.setattr("app.routers.auth.client_ip", lambda _r: ip)


# ---- secret, start-up
@pytest.mark.parametrize("secret", ["", "short", "dev-only-change-me-dev-only-change-me-32b", "x" * 31, "replace-with-a-long-random-string-of-32+chars"])
def test_does_not_start_with_a_missing_or_published_secret(monkeypatch, secret):
    monkeypatch.setattr(settings, "jwt_secret", secret)
    with pytest.raises(RuntimeError):
        config.check_settings()


@pytest.mark.parametrize("change", [{"seed_demo": True}, {"cors_origins": ["*"]}, {"cors_origins": ["http://x.kz"]}, {"cors_origins": []},
                                    {"rate_limit": False}, {"database_url": "sqlite:///x.db"}, {"require_consent": False}])
def test_production_refuses_development_switches(monkeypatch, change):
    good = {"production": True, "seed_demo": False, "cors_origins": ["https://app.example.com"], "rate_limit": True,
            "database_url": "postgresql+psycopg://h/db", "require_consent": True}
    for k, v in good.items():
        monkeypatch.setattr(settings, k, v)
    monkeypatch.delenv("APP_AS_OF")
    config.check_settings()
    for k, v in change.items():
        monkeypatch.setattr(settings, k, v)
    with pytest.raises(RuntimeError):
        config.check_settings()


def test_no_secret_in_the_repository_files():
    root = os.path.join(os.path.dirname(__file__), "../..")
    text = open(os.path.join(root, "docker-compose.yml")).read()
    assert "JWT_SECRET: ${JWT_SECRET:?" in text
    assert all(p.startswith('"127.0.0.1:') for p in re.findall(r'ports: \[([^\]]+)\]', text))
    # the example file holds no value of a secret: JWT_SECRET is there and every key that looks like a secret is empty
    example = dict(line.split("=", 1) for line in open(os.path.join(root, ".env.example")).read().splitlines()
                   if "=" in line and not line.startswith("#"))
    assert example.get("JWT_SECRET") == ""
    assert {k: v for k, v in example.items() if re.search(r"SECRET|TOKEN|PASSWORD|PRIVATE_KEY", k) and v.strip()} == {}
    assert os.getenv("SEED_DEMO") != "0" and "SEED_DEMO: \"1\"" not in text


# ---- tokens and sessions
def test_forged_and_incomplete_tokens_are_rejected(client):
    email, h = reg(client)
    good = jwt.decode(h["Authorization"][7:], settings.jwt_secret, algorithms=["HS256"])
    sign = lambda p, key=settings.jwt_secret, alg="HS256": jwt.encode(p, key, algorithm=alg)  # noqa: E731
    _, other = reg(client)
    sub = jwt.decode(other["Authorization"][7:], settings.jwt_secret, algorithms=["HS256"])["sub"]
    bad = [sign(good, "y" * 40), sign(good, None, "none"), sign({**good, "sub": sub}), sign({**good, "jti": "0" * 32}),
           sign({**good, "exp": 1}), *[sign({k: v for k, v in good.items() if k != drop}) for drop in ("exp", "iat", "sub", "jti")]]
    assert client.get(f"{API}/me", headers=h).status_code == 200
    for t in bad:
        assert client.get(f"{API}/me", headers={"Authorization": f"Bearer {t}"}).status_code == 401


def test_logout_revokes_only_this_session(client):
    email, h = reg(client)
    h2 = {"Authorization": "Bearer " + client.post(f"{API}/auth/login", json={"email": email, "password": PW}).cookies["session"]}
    assert client.post(f"{API}/auth/logout", headers=h).status_code == 200
    assert client.get(f"{API}/me", headers=h).status_code == 401 and client.get(f"{API}/me", headers=h2).status_code == 200


def test_password_change_ends_every_session(client):
    email, h = reg(client)
    assert client.post(f"{API}/auth/password", headers=h, json={"current": "wrong", "new": "another-good-1"}).status_code == 422
    assert client.post(f"{API}/auth/password", headers=h, json={"current": PW, "new": "1234567890"}).status_code == 422
    r = client.post(f"{API}/auth/password", headers=h, json={"current": PW, "new": "another-good-1"})
    assert r.status_code == 200 and client.get(f"{API}/me", headers=h).status_code == 401
    assert client.get(f"{API}/me", headers={"Authorization": "Bearer " + r.cookies["session"]}).status_code == 200
    assert client.post(f"{API}/auth/login", json={"email": email, "password": PW}).status_code == 401


def test_erasure_and_account_deletion(client):
    email, h = reg(client)
    client.patch(f"{API}/me", headers=h, json={"name": "Настоящее имя", "city": "Астана"})
    client.patch(f"{API}/insights/settings", headers=h, json={"thresholds": {}})
    uid = int(client.get(f"{API}/me", headers=h).json()["id"])
    client.delete(f"{API}/me", headers=h)
    assert client.get(f"{API}/me", headers=h).status_code == 401
    with SessionLocal() as db:
        u = db.get(User, uid)
        assert (u.name, u.city, u.insight_settings) == ("Пользователь", "", None)
    h = {"Authorization": "Bearer " + client.post(f"{API}/auth/login", json={"email": email, "password": PW}).cookies["session"]}
    assert client.post(f"{API}/me/delete-account", headers=h, json={"password": "wrong"}).status_code == 422
    assert client.post(f"{API}/me/delete-account", headers=h, json={"password": PW}).status_code == 200
    with SessionLocal() as db:
        assert db.get(User, uid) is None and db.query(AuthSession).filter(AuthSession.user_id == uid).count() == 0
        assert db.query(User).filter(User.email == email).count() == 0


def test_every_user_table_is_erased(client):
    """A new table with user_id must be added to the erasure."""
    import inspect as ins

    from app.core.db import Base
    from app.services import profile
    src = ins.getsource(profile.erase) + "auth_sessions rate_counters"
    missing = [m.class_.__name__ for m in Base.registry.mappers if "user_id" in m.columns and m.class_.__name__ not in src
               and m.class_.__name__ != "AuthSession"]
    assert missing == []


def test_demo_account_is_off_without_the_flag(client, monkeypatch, auth):
    assert client.get(f"{API}/me", headers=auth).status_code == 200
    monkeypatch.setattr(settings, "seed_demo", False)
    assert client.get(f"{API}/me", headers=auth).status_code == 401
    assert client.post(f"{API}/auth/login", json={"email": "demo@zapas.kz", "password": "demo1234"}).status_code == 401


# ---- sign-in
def test_login_attempts_are_limited(client, limits):
    email, _ = reg(client)
    codes = [client.post(f"{API}/auth/login", json={"email": email, "password": "nope"}).status_code for _ in range(7)]
    assert codes == [401] * 5 + [429] * 2
    r = client.post(f"{API}/auth/login", json={"email": email, "password": PW})
    assert r.status_code == 429 and 0 < int(r.headers["retry-after"]) <= 901


def test_successful_login_clears_the_counter(client, limits):
    email, _ = reg(client)
    for _ in range(3):
        for _ in range(4):
            assert client.post(f"{API}/auth/login", json={"email": email, "password": "nope"}).status_code == 401
        assert client.post(f"{API}/auth/login", json={"email": email, "password": PW}).status_code == 200


def test_registration_is_limited(client, limits):
    codes = [client.post(f"{API}/auth/register", json={"email": f"r{i}-{uuid.uuid4().hex[:6]}@example.com", "password": PW, "name": "x"}).status_code
             for i in range(12)]
    assert codes.count(201) == 10 and codes[-1] == 429


def test_proxy_header_is_trusted_only_when_configured(monkeypatch):
    from types import SimpleNamespace

    from app.core.ratelimit import client_ip
    req = SimpleNamespace(headers={"x-forwarded-for": "1.1.1.1, 2.2.2.2"}, client=SimpleNamespace(host="9.9.9.9"))
    assert client_ip(req) == "9.9.9.9"
    monkeypatch.setattr(settings, "trusted_proxy", True)
    assert client_ip(req) == "2.2.2.2"  # the first entry is written by the client


@pytest.mark.parametrize("pw", ["123456", "1234567890", "aaaaaaaaaaaa", "qwertyuiop", "пароль12345", "x" * 129])
def test_weak_or_endless_passwords(client, pw):
    r = client.post(f"{API}/auth/register", json={"email": f"{uuid.uuid4().hex}@example.com", "password": pw, "name": "x"})
    assert r.status_code == 422


def test_unknown_address_takes_as_long_as_a_known_one(client):
    email, _ = reg(client)

    def ms(e):
        t = []
        for _ in range(9):
            s = time.perf_counter()
            assert client.post(f"{API}/auth/login", json={"email": e, "password": "wrong-password"}).status_code == 401
            t.append(time.perf_counter() - s)
        return sorted(t)[4]
    a, b = ms(email), ms("nobody@example.com")
    assert 0.5 < a / b < 2


# ---- another user's objects: every route with an id, and ids inside bodies
@pytest.fixture()
def pair(client):
    d = as_of().isoformat()
    _, a = reg(client, "a")
    _, b = reg(client, "b")
    post = lambda h, p, j: client.post(API + p, headers=h, json=j)  # noqa: E731
    ids = {}
    for who, h in (("a", a), ("b", b)):
        x = {"acc": post(h, "/accounts", {"bank": "K", "name": f"MARK-{who}", "kind": "current", "balance": 1000}).json()["id"]}
        x["acc2"] = post(h, "/accounts", {"bank": "K", "name": f"MARK-{who}", "kind": "current", "balance": 1000}).json()["id"]
        x["tx"] = post(h, "/transactions", {"accountId": x["acc"], "date": d, "amount": -5, "merchant": f"MARK-{who}"}).json()["id"]
        x["tx2"] = post(h, "/transactions", {"accountId": x["acc2"], "date": d, "amount": 5, "merchant": f"MARK-{who}"}).json()["id"]
        x["inc_tx"] = post(h, "/transactions", {"accountId": x["acc"], "date": d, "amount": 500, "merchant": f"MARK-{who}", "kind": "income_salary"}).json()["id"]
        x["ob"] = post(h, "/obligations", {"name": f"MARK-{who}", "kind": "rent", "amount": 100, "dayOfMonth": 5}).json()["id"]
        x["inc"] = post(h, "/income-sources", {"name": f"MARK-{who}", "amount": 100, "dayOfMonth": 5}).json()["id"]
        x["asset"] = post(h, "/assets", {"kind": "vehicle", "name": f"MARK-{who}", "value": 100, "valuedOn": d}).json()["id"]
        x["pl"] = post(h, "/planned-payments", {"name": f"MARK-{who}", "amount": 100, "dueOn": d}).json()["id"]
        post(h, "/goals", {"name": f"MARK-{who}", "target": 100, "deadline": "2028-01"})
        x["goal"] = client.get(f"{API}/goals", headers=h).json()[0]["id"]
        x["dream"] = client.post(f"{API}/dreams", headers=h, json={"name": "Мечта"}).json()["id"]
        x["mcp"] = str(post(h, "/assistant/mcp/tokens", {"name": f"MARK-{who}", "scopes": ["get_reserve"], "expiresInDays": 90}).json()["id"])
        x["contribution"] = post(h, f"/goals/{x['goal']}/contributions", {"amount": 5, "date": d}).json()["contributions"][0]["id"]
        x["cat"] = post(h, "/categories", {"name": f"MARK-{who}"}).json()["id"]
        x["sub"] = post(h, "/subcategories/custom", {"category": x["cat"], "label": f"MARK-{who}"}).json()["id"]
        with SessionLocal() as db:  # an uploaded statement, to be undone (GET /imports/{id}/undo, DELETE /imports/{id})
            owner = db.get(Account, int(x["acc"])).user_id
            imp = ImportBatch(user_id=owner, bank="K", source="pdf", account_id=int(x["acc"]))
            db.add(imp)
            db.commit()
            x["imp"] = str(imp.id)
            link = StatementLink(user_id=owner, statement_key=f"K|*{1000 if who == 'a' else 2000}", currency="KZT", account_id=int(x["acc"]))
            db.add(link)
            db.commit()
            x["link"] = str(link.id)
            note = AssistantMessage(user_id=owner, kind="missed", dedupe_key="test", facts={"name": f"MARK-{who}"})
            db.add(note)
            db.commit()
            x["msg"] = str(note.id)
        post(h, "/daily-needs", {"name": f"MARK-{who}", "amount": 10})
        x["need"] = client.get(f"{API}/money-plan", headers=h).json()["needs"][0]["id"]
        post(h, "/scenarios", {"name": f"MARK-{who}", "shocks": []})
        x["sc"] = client.get(f"{API}/scenarios", headers=h).json()[0]["id"]
        post(h, "/transactions/bulk-categorize", {"merchant": f"MARK-{who}", "category": "food"})
        x["rule"] = client.get(f"{API}/merchant-rules", headers=h).json()[0]["id"]
        client.put(f"{API}/allocation-rules", headers=h, json=[{"name": "Налог", "kind": "tax", "mode": "percent", "value": 3}])
        x["mask"] = post(h, "/savings-masks", {"pattern": f"MARK-{who}"}).json()[0]["id"]
        x["group"] = str(post(h, "/savings-start/groups", {"label": f"MARK-{who}", "keys": ["mark"]}).json()["id"])
        client.put(f"{API}/savings-start/target", headers=h, json={"kind": "category", "ref": "cafe", "limit": 5})
        with SessionLocal() as db:
            owner = db.get(Account, int(x["acc"])).user_id
            x["spend"] = str(db.scalar(select(SpendTarget.id).where(SpendTarget.user_id == owner)))
        x["month"] = d[:7]
        ids[who] = x
    return a, b, ids["a"], ids["b"], d


PARAM = {"token_id": "mcp", "group_id": "group", "spend_target_id": "spend", "message_id": "msg", "category_id": "cat", "contribution_id": "contribution", "mask_id": "mask", "month": "month", "account_id": "acc", "tx_id": "tx", "ob_id": "ob", "inc_id": "inc", "goal_id": "goal", "dream_id": "dream", "pid": "pl", "need_id": "need",
         "scenario_id": "sc", "rule_id": "rule", "target_id": "ob", "asset_id": "asset", "import_id": "imp", "link_id": "link",
         "sub_id": "sub", "category": "cat"}
BODY = {"POST /assistant/messages/{message_id}/actions": {"action": "read"},
        "PATCH /accounts/{account_id}": {"name": "x"}, "PATCH /imports/links/{link_id}": {"accountId": "B.acc"}, "POST /accounts/{account_id}/checkpoints": {"balance": 1, "asOf": "D"},
        "POST /income-sources/{inc_id}/late": {"period": "2026-10-01", "answer": "ended"},
        "POST /accounts/{account_id}/move-operations": {"targetAccountId": "B.acc"}, "PATCH /transactions/{tx_id}": {"category": "food"},
        "PATCH /categories/{category_id}": {"hidden": True},
        "PATCH /subcategories/custom/{sub_id}": {"label": "x"}, "PUT /transactions/{tx_id}/sub": {"subId": None},
        "POST /subcategories/survey/{category}/answer": {"choices": []}, "POST /subcategories/survey/{category}/skip": {},
        "POST /categories/{category}/not-this": {"subId": "cafe.coffee"},
        "PATCH /transactions/{tx_id}/kind": {"kind": "income"}, "POST /transactions/{tx_id}/hint": {"accept": False}, "PATCH /obligations/{ob_id}": {"amount": 1},
        "POST /obligations/{ob_id}/match-rules": {"pattern": "abc"}, "PATCH /obligations/{ob_id}/match-rules/{rule_id}": {"pattern": "abc"},
        "POST /obligations/{ob_id}/payments/{tx_id}/reject": {}, "POST /obligations/{ob_id}/payments": {"transactionId": "1"},
        "PUT /obligations/{ob_id}/paid-months/{month}": {}, "PUT /obligations/{ob_id}/amounts/{month}": {"amount": 5},
        "POST /goals/{goal_id}/contributions": {"amount": 5, "date": "D"}, "POST /goals/{goal_id}/withdrawals": {"amount": 5, "date": "D"}, "PATCH /goals/{goal_id}": {"name": "x"}, "PATCH /dreams/{dream_id}": {"name": "x"}, "POST /dreams/{dream_id}/stages": {"goalId": "1"}, "PUT /transactions/{tx_id}/goal": {"goalId": None},
        "POST /income-sources/{inc_id}/receipts": {"transactionId": "1"},
        "PATCH /income-sources/{inc_id}": {"amount": 1}, "PATCH /assets/{asset_id}": {"name": "x"}, "PATCH /planned-payments/{pid}": {"amount": 1},
        "POST /planned-payments/{pid}/settle": {"accountId": "B.acc"}, "PUT /daily-needs/{need_id}": {"name": "x", "amount": 1},
        "PUT /rules/{target_type}/{target_id}": {"kind": "per_day", "params": {"perDay": 1}},
        "PUT /overrides/{target_type}/{target_id}/{month}": {"amount": 1}, "POST /income-allocations/{tx_id}": {"action": "confirm"},
        "POST /loans/{ob_id}/prepay": {"amount": 1}, "POST /loans/{ob_id}/close": {}, "POST /loans/{ob_id}/reopen": {}}
NOT_OBJECTS = {"GET /macro/series/{code}", "POST /insights/{insight_id}/dismiss",
               "GET /explain/{number_id}", "GET /stress/scenarios/{sc_id}", "GET /scenarios/catalog/{sid}", "POST /scenarios/catalog/{sid}/run",
               "DELETE /auth/sessions/{session_id}", "DELETE /auth/passkeys/{passkey_id}",
               "DELETE /me/identities/{key}", "POST /me/identities/{key}/start", "GET /auth/oauth/{key}/start", "GET /auth/oauth/{key}/callback"}  # a provider name of the signed-in person (tests/test_oauth.py)  # a session of the signed-in person; another one's id answers 404 (tests/test_profile_sessions.py); a number name (its ?ref= object is tested in test_explain); a catalogue scenario id, not an object
ROLE_PREFIXES = ("/admin", "/system", "/shared", "/shares", "/support")  # /support: the chat belongs to whoever holds its token (tests/test_support_crm.py)  # tested by role, not by owner: tests/test_roles.py


def _state(client, h):
    paths = ("/accounts", "/categories", "/transactions", "/obligations", "/income-sources", "/goals", "/planned-payments", "/scenarios", "/merchant-rules", "/money-plan", "/assets")
    return {p: client.get(API + p, headers=h).json() for p in paths}


def test_no_route_reaches_another_users_object(client, pair):
    """Every route with an id in the path is called by the wrong user; a new route without a body here fails the test."""
    a, b, ia, ib, d = pair
    before = _state(client, a)
    fill = lambda v: {"D": d, "B.acc": ib["acc"]}.get(v, v)  # noqa: E731
    seen = 0
    for path, methods in app.openapi()["paths"].items():
        for m in methods:
            key = f"{m.upper()} {path.removeprefix(API)}"
            if "{" not in path or key in NOT_OBJECTS or key.split(" ", 1)[1].startswith(ROLE_PREFIXES):
                continue
            assert m in ("get", "delete") or key in BODY or key.endswith(("/void", "/restore")), f"describe the body of {key}"
            url = path.replace("{target_type}", "obligation").replace("{month}", "2026-11")
            if key == "POST /income-allocations/{tx_id}":
                url = url.replace("{tx_id}", ia["inc_tx"])
            url = re.sub(r"{(\w+)}", lambda x: ia[PARAM[x.group(1)]], url)
            body = {k: fill(v) if isinstance(v, str) else v for k, v in BODY.get(key, {}).items()}
            r = client.request(m, url, headers=b, json=body if m not in ("get", "delete") else None)
            assert r.status_code == 404, (key, r.status_code, r.text)
            assert "MARK-a" not in r.text
            missing = client.request(m, re.sub(re.escape(ia["acc"]) + "(?=/|$)", "999999999", url, count=1), headers=b,
                                     json=body if m not in ("get", "delete") else None)
            if "/accounts/" in url:
                assert missing.json() == r.json()  # the same answer as for an object that does not exist
            seen += 1
    assert seen >= 25
    assert _state(client, a) == before


def test_ids_inside_bodies_belong_to_the_user(client, pair):
    a, b, ia, ib, d = pair
    before = _state(client, a)
    for m, p, j in [("POST", "/transactions", {"accountId": ia["acc"], "date": d, "amount": -5, "merchant": "x"}),
                    ("PATCH", f"/transactions/{ib['tx']}", {"accountId": ia["acc"]}),
                    ("POST", f"/accounts/{ib['acc']}/move-operations", {"targetAccountId": ia["acc"]}),
                    ("POST", f"/planned-payments/{ib['pl']}/settle", {"transactionId": ia["tx"]}),
                    ("POST", f"/obligations/{ib['ob']}/payments", {"transactionId": ia["tx"]}),
                    ("POST", f"/income-sources/{ib['inc']}/receipts", {"transactionId": ia["inc_tx"]}),
                    ("POST", f"/planned-payments/{ib['pl']}/settle", {"accountId": ia["acc"]}),
                    ("PATCH", f"/planned-payments/{ib['pl']}", {"accountId": ia["acc"]}),
                    ("POST", "/planned-payments", {"name": "x", "amount": 1, "dueOn": d, "accountId": ia["acc"]}),
                    ("POST", "/transfers", {"fromAccountId": ia["acc"], "toAccountId": ib["acc"], "amount": 1, "date": d, "requestId": uuid.uuid4().hex}),
                    ("POST", "/transfers", {"fromAccountId": ib["acc"], "toAccountId": ia["acc"], "amount": 1, "date": d, "requestId": uuid.uuid4().hex}),
                    ("POST", "/transfers/pair", {"transactionId": ia["tx"], "accountId": ib["acc"]}),
                    ("POST", "/transfers/pair", {"transactionId": ib["tx"], "accountId": ia["acc"]}),
                    ("POST", "/transfers/link", {"outId": ia["tx"], "inId": ia["tx2"]}), ("POST", "/transfers/link", {"outId": ib["tx"], "inId": ia["tx2"]})]:
        r = client.request(m, API + p, headers=b, json=j)
        assert r.status_code == 404 and "MARK-a" not in r.text, (m, p, r.status_code, r.text)
    r = client.put(f"{API}/rules/obligation/{ib['ob']}", headers=b, json={"kind": "formula", "expression": f"ob_{ia['ob']}"})
    assert r.status_code == 422
    assert client.post(f"{API}/rules/preview", headers=b, json={"kind": "percent_of", "params": {"percent": 100, "ref": f"pl_{ia['pl']}"}}).json()["amount"] is None
    assert _state(client, a) == before
    # fields that decide ownership are ignored
    r = client.post(f"{API}/accounts", headers=b, json={"bank": "K", "name": "m", "kind": "current", "user_id": 1, "userId": 1, "id": ia["acc"]})
    assert r.json()["id"] != ia["acc"]


def test_lists_and_summaries_do_not_mix_users(client, pair):
    _, b, _, _, _ = pair
    for path, methods in app.openapi()["paths"].items():
        if "get" in methods and "{" not in path and not path.removeprefix(API).startswith(ROLE_PREFIXES) and path != f"{API}/me/export":
            r = client.get(path, headers=b, params={"month": as_of().isoformat()[:7], "city": "Алматы", "amount": 100})
            assert r.status_code == 200 and "MARK-a" not in r.text, path


def test_only_the_expected_routes_work_without_signing_in(client):
    open_ = {"POST /api/v1/auth/register", "POST /api/v1/auth/login", "POST /api/v1/auth/telegram", "POST /api/v1/auth/telegram/register", "POST /api/v1/auth/telegram/link", "POST /api/v1/auth/telegram/email", "POST /api/v1/auth/telegram/email/verify", "GET /api/v1/auth/oauth/{key}/start", "GET /api/v1/auth/oauth/{key}/callback", "POST /api/v1/auth/oauth/complete", "POST /api/v1/auth/email/confirm", "POST /api/v1/auth/password/forgot", "POST /api/v1/auth/password/reset", "POST /api/v1/auth/passkey/options", "POST /api/v1/auth/passkey/login", "GET /api/v1/rates", "GET /healthz",
             "POST /api/v1/client-errors", "GET /api/v1/features/public", "GET /api/v1/support/faq", "GET /api/v1/support/thread", "POST /api/v1/support/say"}
    for path, methods in app.openapi()["paths"].items():
        for m in methods:
            r = client.request(m, re.sub(r"{\w+}", "1", path))
            assert (r.status_code == 401) != (f"{m.upper()} {path}" in open_), (m, path, r.status_code)
    for p in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(p).status_code == 404
    assert client.get("/healthz").json() == {"status": "ok"}


# ---- transfers
def _accounts(client, h, balance, on=None):
    on = on or as_of().isoformat()
    f = lambda n, v: client.post(f"{API}/accounts", headers=h, json={"bank": "K", "name": n, "kind": "current", "balance": v, "balanceAsOf": on}).json()["id"]  # noqa: E731
    return f("from", balance), f("to", 0)


@pytest.mark.parametrize("same_day", [True, False])
@pytest.mark.parametrize("same_key,amount,legs", [(True, 100, 2), (False, 100, 2), (False, 30, 6)])
def test_concurrent_transfers_neither_duplicate_nor_overdraw(client, same_key, amount, legs, same_day):
    _, h = reg(client)
    src, dst = _accounts(client, h, 100, as_of().isoformat() if same_day else "2026-10-01")
    key, codes = uuid.uuid4().hex, []

    def go(i):
        codes.append(client.post(f"{API}/transfers", headers=h, json={
            "fromAccountId": src, "toAccountId": dst, "amount": amount, "date": as_of().isoformat(),
            "requestId": key if same_key else f"{key[:30]}{i}"}).status_code)
    th = [threading.Thread(target=go, args=(i,)) for i in range(8)]
    [t.start() for t in th]
    [t.join() for t in th]
    assert len(client.get(f"{API}/transactions", headers=h).json()) == legs, codes
    assert codes.count(201) == (8 if same_key else legs // 2) and set(codes) <= {201, 422}
    if not same_day:
        assert next(a for a in client.get(f"{API}/accounts", headers=h).json() if a["id"] == src)["currentBalance"] >= 0


def test_transfer_key_belongs_to_one_user_and_one_body(client):
    _, a = reg(client)
    _, b = reg(client)
    key = uuid.uuid4().hex
    body = lambda h, amount=10: dict(zip(("fromAccountId", "toAccountId"), _accounts(client, h, 100), strict=True), amount=amount,  # noqa: E731
                                     date=as_of().isoformat(), requestId=key)
    ba = body(a)
    r = client.post(f"{API}/transfers", headers=a, json=ba)
    assert client.post(f"{API}/transfers", headers=a, json=ba).json() == r.json()
    assert client.post(f"{API}/transfers", headers=a, json={**ba, "amount": 11}).status_code == 409
    rb = client.post(f"{API}/transfers", headers=b, json=body(b))
    assert rb.status_code == 201 and {t["id"] for t in rb.json()}.isdisjoint({t["id"] for t in r.json()})
    client.delete(f"{API}/transactions/{r.json()[0]['id']}", headers=a)
    assert client.post(f"{API}/transfers", headers=a, json=ba).status_code == 409  # a late repeat does not bring it back
    with SessionLocal() as db:
        assert db.query(TransferRequest).filter(TransferRequest.request_id == key).count() == 2


def test_failed_transfer_does_not_use_up_the_key(client):
    _, h = reg(client)
    src, dst = _accounts(client, h, 10)
    j = {"fromAccountId": src, "toAccountId": dst, "amount": 50, "date": as_of().isoformat(), "requestId": uuid.uuid4().hex}
    assert client.post(f"{API}/transfers", headers=h, json=j).status_code == 422
    client.post(f"{API}/accounts/{src}/checkpoints", headers=h, json={"balance": 100, "asOf": as_of().isoformat()})
    assert client.post(f"{API}/transfers", headers=h, json=j).status_code == 201


# ---- input
def test_bad_input_is_a_4xx(client):
    _, h = reg(client)
    d = as_of().isoformat()
    src, dst = _accounts(client, h, 100)
    ob = client.post(f"{API}/obligations", headers=h, json={"name": "x", "kind": "rent", "amount": 1, "dayOfMonth": 5}).json()["id"]
    big = "9" * 30
    cases = [("POST", "/transactions", f'{{"accountId":"²","date":"{d}","amount":1,"merchant":"x"}}'),
             ("POST", "/transactions", f'{{"accountId":"{big}","date":"{d}","amount":1,"merchant":"x"}}'),
             ("POST", "/transactions", f'{{"accountId":"{src}","date":"2026-02-31","amount":1,"merchant":"x"}}'),
             ("POST", "/transactions", f'{{"accountId":"{src}","date":"{d}","amount":NaN,"merchant":"x"}}'),
             ("POST", "/transactions", f'{{"accountId":"{src}","date":"{d}","amount":1,"merchant":"{"x" * 5000}"}}'),
             ("POST", "/goals", '{"name":"x","target":1e308,"deadline":"2028-01"}'), ("POST", "/goals", '{"name":"x","target":Infinity,"deadline":"2028-01"}'),
             ("POST", "/goals", '{"name":"x","target":1,"deadline":"2028-99"}'), ("GET", f"/accounts/{big}/checkpoints", ""),
             ("GET", f"/transactions?account={big}", ""), ("GET", "/transactions?limit=-1", ""), ("GET", "/transactions?offset=-5", ""),
             ("GET", "/dashboard/summary?month=2026-99", ""), ("GET", "/obligations/dti-payments?month=zzz", ""),
             ("POST", "/planned-payments", '{"name":"x","amount":1,"dueOn":"2026-02-31"}'),
             ("POST", "/transfers", f'{{"fromAccountId":"{src}","toAccountId":"{dst}","amount":1,"date":"2026-02-31","requestId":"bbbbbbbb"}}'),
             ("PUT", f"/rules/obligation/{big}", '{"kind":"per_day","params":{"perDay":1}}'),
             ("POST", "/rules/preview", '{"kind":"per_day","params":{"perDay":1},"month":"0000-00"}'),
             ("PUT", f"/overrides/obligation/{ob}/2026-99", '{"amount":1}'), ("POST", "/imports", "[]"), ("POST", "/imports", '{"bank":1}'),
             ("POST", "/imports", "{"), ("POST", "/scenarios", f'{{"name":"{"x" * 100000}","shocks":[]}}'), ("PATCH", "/me", '{"timezone":"../../etc/passwd"}'),
             ("PATCH", "/me", '{"workHours":1e400}'), ("POST", "/obligations", '{"name":"x","kind":"rent","amount":1e300,"dayOfMonth":5}'),
             ("PATCH", "/me", '{"timezone":"Asia"}')]
    for m, p, body in cases:
        r = client.request(m, API + p, headers={**h, "content-type": "application/json"}, content=body)
        assert 400 <= r.status_code < 500, (m, p, body[:60], r.status_code)
    for params in ({"perDay": "NaN"}, {"perDay": "Infinity"}, {"perDay": "1e999999"}, {"perDay": "-1"}):
        r = client.post(f"{API}/rules/preview", headers=h, json={"kind": "per_day", "params": params})
        assert r.status_code == 200 and r.json()["error"]
    for p in ("/transactions", "/money-plan", "/accounts", "/goals", "/resilience"):
        assert client.get(API + p, headers=h).status_code == 200


def test_sql_in_search_is_text(client, pair):
    a, b, *_ = pair
    for q in ("' OR 1=1 --", "%' OR '1'='1", "x'; DROP TABLE users; --"):
        assert client.get(f"{API}/transactions", headers=b, params={"q": q}).json() == []
    assert client.get(f"{API}/me", headers=a).status_code == 200


def test_body_size_is_limited(client):
    _, h = reg(client)
    big = b'{"merchant":"' + b"x" * 300_000 + b'"}'
    assert client.post(f"{API}/transactions", headers={**h, "content-type": "application/json"}, content=big).status_code == 413

    def chunks():  # no Content-Length
        for _ in range(40):
            yield b"x" * 10_000
    assert client.post(f"{API}/transactions", headers={**h, "content-type": "application/json"}, content=chunks()).status_code in (400, 413)
    r = client.post(f"{API}/imports/preview", headers=h, data={"bank": "kaspi"}, files={"file": ("../../x.pdf", b"0" * 12_000_000, "application/pdf")})
    assert r.status_code == 413


# ---- files
def _pdf(pages):
    from reportlab.pdfgen import canvas
    b = io.BytesIO()
    c = canvas.Canvas(b)
    for _ in range(pages):
        c.drawString(50, 800, "Kaspi Gold")
        c.showPage()
    c.save()
    return b.getvalue()


def test_pdf_with_too_many_pages_and_broken_files(client):
    _, h = reg(client)
    up = lambda data: client.post(f"{API}/imports/preview", headers=h, data={"bank": "kaspi"}, files={"file": ("x.pdf", data, "application/pdf")})  # noqa: E731
    r = up(_pdf(201))
    assert r.status_code == 422 and "200 страниц" in r.json()["detail"]
    assert up(b"%PDF-1.4 broken").status_code == 422 and up(b"PK\x03\x04zip").status_code == 422


def test_slow_parsing_is_stopped_and_does_not_block_others(client, monkeypatch):
    _, h = reg(client)
    monkeypatch.setattr(sandbox, "TIMEOUT", 2)
    real = subprocess.run
    monkeypatch.setattr(sandbox.subprocess, "run", lambda cmd, **kw: real([sys.executable, "-c", "import time; time.sleep(60)"], **kw))
    out = {}

    def slow():
        s = time.perf_counter()
        out["r"] = client.post(f"{API}/imports/preview", headers=h, data={"bank": "kaspi"}, files={"file": ("x.pdf", b"x", "application/pdf")})
        out["t"] = time.perf_counter() - s
    t = threading.Thread(target=slow)
    t.start()
    time.sleep(0.5)
    s = time.perf_counter()
    assert client.get("/healthz").status_code == 200 and time.perf_counter() - s < 1
    t.join()
    assert out["r"].status_code == 422 and out["t"] < 10


def test_parser_process_gets_no_secrets(monkeypatch):
    seen = {}
    real = subprocess.run
    monkeypatch.setattr(sandbox.subprocess, "run", lambda cmd, **kw: seen.update(kw) or real(cmd, **kw))
    sandbox._run(b"x", "kaspi")
    assert set(seen["env"]) == {"PATH", "PYTHONPATH", "LANG", "PYTHONIOENCODING", "PARSE_MEMORY_MB"}


# ---- headers
def test_headers_and_cors(client):
    r = client.get("/healthz")
    h = r.headers
    assert h["x-content-type-options"] == "nosniff" and h["x-frame-options"] == "DENY" and h["cache-control"] == "no-store"
    assert "frame-ancestors 'none'" in h["content-security-policy"] and h["referrer-policy"] == "no-referrer" and h["x-request-id"]
    r = client.options(f"{API}/me", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"})
    assert "access-control-allow-origin" not in r.headers
    # the sign-in cookie goes only with requests from the listed origins
    assert client.get("/healthz", headers={"Origin": settings.cors_origins[0]}).headers["access-control-allow-credentials"] == "true"
    assert "access-control-allow-origin" not in client.get("/healthz", headers={"Origin": "https://evil.example"}).headers


def test_hsts_in_production(client, monkeypatch):
    assert "strict-transport-security" not in client.get("/healthz").headers
    monkeypatch.setattr(settings, "production", True)
    assert "max-age=31536000" in client.get("/healthz").headers["strict-transport-security"]


def test_unexpected_errors_reveal_nothing():
    from fastapi.testclient import TestClient

    boom = TestClient(app, raise_server_exceptions=False)

    @app.get("/_boom")
    def _boom():
        raise RuntimeError("SELECT secret FROM users")
    try:
        r = boom.get("/_boom")
        assert r.status_code == 500 and "secret" not in r.text and r.json()["title"] == "Что-то сломалось у нас"
    finally:
        app.router.routes[:] = [x for x in app.router.routes if getattr(x, "path", "") != "/_boom"]
        app.openapi_schema = None
