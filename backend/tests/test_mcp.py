"""The MCP server and its tokens (ADR-0013): only the figures a person ticked, only for them, nothing without a token."""
import json
import uuid
from datetime import timedelta

from app.core.config import settings
from app.core.db import SessionLocal
from app.models import McpToken
from app.services import mcp_tokens

API = "/api/v1"
ALL = ["get_spending_limit", "get_reserve", "search_knowledge"]


def ok(r, code=200):
    assert r.status_code == code, r.text
    return r.json()


def person(client, balance=300_000):
    email = f"mcp-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(f"{API}/auth/register", json={"email": email, "password": "secret-test-12", "name": "Секретное Имя"})
    assert r.status_code == 201, r.text
    h = {"Authorization": f"Bearer {r.cookies['session']}"}
    ok(client.post(f"{API}/accounts", headers=h, json={"bank": "cash", "name": "Карта 4400123412341234", "kind": "cash",
                                                       "currency": "KZT", "balance": balance}), 201)
    return h, email


def connect(client, h, scopes=ALL, name="Claude Desktop", days=90):
    return ok(client.post(f"{API}/assistant/mcp/tokens", headers=h,
                          json={"name": name, "scopes": scopes, "expiresInDays": days}), 201)


def rpc(client, token, method, params=None, rid=1, code=200):
    body = {"jsonrpc": "2.0", "method": method, **({"id": rid} if rid is not None else {}),
            **({"params": params} if params is not None else {})}
    r = client.post(f"{API}/mcp", json=body, headers={"Authorization": f"Bearer {token}"} if token else {})
    assert r.status_code == code, r.text
    return r.json() if r.content else None


def call(client, token, name, args=None):
    return rpc(client, token, "tools/call", {"name": name, "arguments": args or {}})


def test_the_client_connects_lists_only_its_tools_and_reads_figures(client):
    h, _ = person(client)
    t = connect(client, h)["token"]
    init = rpc(client, t, "initialize", {"protocolVersion": "2025-06-18"})["result"]
    assert init["protocolVersion"] == "2025-06-18" and "tools" in init["capabilities"]
    assert rpc(client, t, "initialize", {"protocolVersion": "1999-01-01"})["result"]["protocolVersion"] == "2025-06-18"
    assert rpc(client, t, "notifications/initialized", rid=None, code=202) is None
    assert rpc(client, t, "ping")["result"] == {}
    tools = rpc(client, t, "tools/list")["result"]["tools"]
    assert [x["name"] for x in tools] == ALL and all(x["annotations"]["readOnlyHint"] for x in tools)
    got = call(client, t, "get_spending_limit")["result"]
    assert got["isError"] is False and json.loads(got["content"][0]["text"])["liquid"] == 300_000
    found = json.loads(call(client, t, "search_knowledge", {"query": "как считается сколько можно тратить"})
                       ["result"]["content"][0]["text"])
    assert found and found[0]["id"] == "explain:safe_daily"


def test_a_tool_outside_the_scopes_does_not_exist_for_the_client(client):
    h, _ = person(client)
    t = connect(client, h, scopes=["get_reserve"])["token"]
    assert [x["name"] for x in rpc(client, t, "tools/list")["result"]["tools"]] == ["get_reserve"]
    for name in ("get_spending_limit", "drop_everything"):
        assert call(client, t, name)["error"]["code"] == -32602
    assert call(client, t, "search_knowledge", {})["error"]["code"] == -32602
    assert rpc(client, t, "resources/list")["error"]["code"] == -32601


def test_each_token_reads_only_its_owner_and_no_secret_leaves(client):
    h1, e1 = person(client, 300_000)
    h2, _ = person(client, 5_000_000)
    t1, t2 = connect(client, h1)["token"], connect(client, h2)["token"]
    a = json.loads(call(client, t1, "get_spending_limit")["result"]["content"][0]["text"])
    b = json.loads(call(client, t2, "get_spending_limit")["result"]["content"][0]["text"])
    assert a["liquid"] == 300_000 and b["liquid"] == 5_000_000
    text = json.dumps([a, b, rpc(client, t1, "tools/list")], ensure_ascii=False)
    for secret in ("4400123412341234", "Секретное", e1, "mcp-"):
        assert secret not in text, secret


def test_nothing_works_without_a_good_token(client, new_user):
    assert client.post(f"{API}/mcp", json={}).status_code == 401
    assert client.post(f"{API}/mcp", json={}, headers={"Authorization": "Bearer mcp_nonsense"}).status_code == 401
    # the token of a session is not a token of MCP, and a token of MCP is not a session
    session = new_user["Authorization"].split()[1]
    assert client.post(f"{API}/mcp", json={}, headers={"Authorization": f"Bearer {session}"}).status_code == 401
    t = connect(client, new_user)["token"]
    assert client.get(f"{API}/me", headers={"Authorization": f"Bearer {t}"}).status_code == 401
    assert client.get(f"{API}/mcp", headers={"Authorization": f"Bearer {t}"}).status_code == 405
    assert client.post(f"{API}/mcp", json=[], headers={"Authorization": f"Bearer {t}"}).json()["error"]["code"] == -32600
    other_site = {"Authorization": f"Bearer {t}", "Origin": "https://evil.example"}
    assert client.post(f"{API}/mcp", json={}, headers=other_site).status_code == 403


def test_a_revoked_or_expired_token_stops_at_once(client):
    h, _ = person(client)
    made = connect(client, h)
    t = made["token"]
    assert rpc(client, t, "ping")
    ok(client.delete(f"{API}/assistant/mcp/tokens/{made['id']}", headers=h))
    assert client.post(f"{API}/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"},
                       headers={"Authorization": f"Bearer {t}"}).status_code == 401
    t2 = connect(client, h)
    with SessionLocal() as db:
        row = db.get(McpToken, t2["id"])
        row.expires_at = row.expires_at - timedelta(days=200)
        db.commit()
    assert client.post(f"{API}/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"},
                       headers={"Authorization": f"Bearer {t2['token']}"}).status_code == 401


def test_the_token_is_shown_once_and_only_its_hash_is_kept(client):
    h, _ = person(client)
    made = connect(client, h)
    listed = ok(client.get(f"{API}/assistant/mcp/tokens", headers=h))
    assert "token" not in listed["items"][0] and listed["items"][0]["prefix"] == made["token"][:8]
    assert {s["id"] for s in listed["scopes"]} == set(mcp_tokens.scopes()) and listed["days"] == [30, 90, 365]
    with SessionLocal() as db:
        row = db.get(McpToken, made["id"])
        assert made["token"] not in (row.token_hash, row.prefix) and len(row.token_hash) == 64


def test_the_page_of_tokens_is_the_persons_own_and_limited(client):
    h1, _ = person(client)
    h2, _ = person(client)
    made = connect(client, h1)
    assert client.delete(f"{API}/assistant/mcp/tokens/{made['id']}", headers=h2).status_code == 404
    assert ok(client.get(f"{API}/assistant/mcp/tokens", headers=h2))["items"] == []
    bad = client.post(f"{API}/assistant/mcp/tokens", headers=h1, json={"name": "x", "scopes": ["nope"], "expiresInDays": 90})
    assert bad.status_code == 422
    assert client.post(f"{API}/assistant/mcp/tokens", headers=h1,
                       json={"name": "x", "scopes": ["get_reserve"], "expiresInDays": 7}).status_code == 422
    for _ in range(mcp_tokens.MAX_ACTIVE - 1):
        connect(client, h1)
    assert client.post(f"{API}/assistant/mcp/tokens", headers=h1,
                       json={"name": "x", "scopes": ["get_reserve"], "expiresInDays": 90}).status_code == 409


def test_the_journal_names_tools_and_never_arguments_or_answers(client):
    h, _ = person(client)
    t = connect(client, h, scopes=["get_reserve", "search_knowledge"])["token"]
    call(client, t, "search_knowledge", {"query": "СЕКРЕТНЫЙ ЗАПРОС"})
    call(client, t, "get_reserve")
    call(client, t, "get_spending_limit")  # not in scope: refused and written down
    items = ok(client.get(f"{API}/assistant/mcp/calls", headers=h))["items"]
    assert [(c["tool"], c["ok"]) for c in items] == [("get_spending_limit", False), ("get_reserve", True),
                                                       ("search_knowledge", True)]
    assert {c["token"] for c in items} == {"Claude Desktop"}
    assert "СЕКРЕТНЫЙ" not in json.dumps(items, ensure_ascii=False)


def test_a_token_is_rate_limited(client, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit", True)
    h, _ = person(client)
    t = connect(client, h)["token"]
    codes = [client.post(f"{API}/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"},
                         headers={"Authorization": f"Bearer {t}"}).status_code for _ in range(122)]
    assert codes[:120] == [200] * 120 and codes[120:] == [429, 429]


# ── operations: two separate scopes, off unless ticked ──

OPS = ["get_operations", "get_operations_with_merchants"]


def _ops(email, rows):
    from app.core.config import as_of
    from app.models import Account, Transaction, User

    with SessionLocal() as db:
        u = db.query(User).filter(User.email == email).one()
        acc = db.query(Account).filter(Account.user_id == u.id).first().id
        today = as_of(u)
        for ago, amount, merchant, kw in rows:
            db.add(Transaction(user_id=u.id, account_id=acc, booked_on=today - timedelta(days=ago),
                               amount_minor=amount * 100, currency="KZT", merchant=merchant,
                               category_id=kw.pop("category", "food"), dedup_key=uuid.uuid4().hex, **kw))
        db.commit()


def _read(client, t, name, args=None):
    return json.loads(call(client, t, name, args)["result"]["content"][0]["text"])


def test_operations_come_without_places_unless_that_scope_is_ticked(client):
    h, email = person(client)
    _ops(email, [(1, -5000, "Magnum Cash&Carry", {"user_note": "секретная заметка"}),
                 (2, 40_000, "Работодатель", {"category": "salary"}),
                 (3, -900, "Моя кофейня", {"source": "manual"})])
    plain = connect(client, h, scopes=["get_operations"])["token"]
    assert [x["name"] for x in rpc(client, plain, "tools/list")["result"]["tools"]] == ["get_operations"]
    got = _read(client, plain, "get_operations")
    assert got["count"] == 3 and got["more"] is False
    assert [x["amount"] for x in got["operations"]] == [-5000, 40_000, -900]  # newest first
    text = json.dumps(got, ensure_ascii=False)
    for secret in ("Magnum", "Работодатель", "кофейня", "заметка", "merchant"):
        assert secret not in text
    assert call(client, plain, "get_operations_with_merchants")["error"]["code"] == -32602

    full = connect(client, h, scopes=OPS)["token"]
    rows = _read(client, full, "get_operations_with_merchants")["operations"]
    assert rows[0]["merchant"] == "Magnum Cash&Carry" and rows[2]["merchant"] == "(введено вручную)"
    assert "заметка" not in json.dumps(rows, ensure_ascii=False) and "кофейня" not in json.dumps(rows, ensure_ascii=False)


def test_operations_limits_cancelled_ones_and_other_people(client):
    h, email = person(client)
    _ops(email, [(i, -100 - i, "Shop", {}) for i in range(5)] + [(1, -777, "Shop", {"voided": True}),
                                                                 (200, -555, "Old", {})])
    other_h, other_email = person(client)
    _ops(other_email, [(1, -123_456, "Чужой магазин", {})])
    t = connect(client, h, scopes=OPS)["token"]
    got = _read(client, t, "get_operations", {"days": 3, "limit": 2})
    assert got["count"] == 2 and got["more"] is True
    everything = _read(client, t, "get_operations", {"days": 9999, "limit": 9999})  # clamped to 90 days
    amounts = [x["amount"] for x in everything["operations"]]
    assert -777 not in amounts and -555 not in amounts and -123_456 not in amounts and len(amounts) == 5
    junk = _read(client, t, "get_operations", {"days": "много", "limit": True})  # not whole numbers: the defaults
    assert junk["count"] == 5


def test_operations_are_not_offered_to_the_in_app_assistant():
    from app.services import assistant_tools

    assert not set(assistant_tools.OPERATIONS) & set(assistant_tools.TOOLS)
