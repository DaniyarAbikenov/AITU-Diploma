"""The heavy answers: computed once for equal requests that arrive together and built by few at a time; the requests in
flight never outnumber the connections of the pool (the rest get 429 with Retry-After, not an error 500)."""
import asyncio
import base64
from types import SimpleNamespace

import pytest
from sqlalchemy import event

from app.core import respcache
from app.core.db import engine
from tests.conftest import API

RUN = {"shocks": [{"type": "fx", "value": 20}], "days": 90}


@pytest.fixture()
def on(monkeypatch):
    monkeypatch.setenv("RESPONSE_CACHE_SECONDS", "30")
    respcache.clear()
    yield
    respcache.clear()


def _count(call):
    seen: list[str] = []
    listener = lambda conn, cur, stmt, *a: seen.append(stmt)  # noqa: E731
    event.listen(engine, "before_cursor_execute", listener)
    try:
        r = call()
    finally:
        event.remove(engine, "before_cursor_execute", listener)
    return r, len(seen)


def _warm(client, h):
    client.get(f"{API}/me", headers=h)


@pytest.mark.parametrize("path", ["/resilience", "/forecast/month-end"])
def test_more_heavy_reads_come_from_memory(client, new_user, on, path):
    _warm(client, new_user)
    first, n1 = _count(lambda: client.get(f"{API}{path}", headers=new_user))
    second, n2 = _count(lambda: client.get(f"{API}{path}", headers=new_user))
    assert first.status_code == 200 and second.content == first.content
    assert n1 > 0 and n2 == 0


def test_scenario_run_does_not_throw_other_answers_away(client, new_user, on):
    _warm(client, new_user)
    client.get(f"{API}/money-plan", headers=new_user)
    assert client.post(f"{API}/scenarios/run", headers=new_user, json=RUN).status_code == 200
    _, n = _count(lambda: client.get(f"{API}/money-plan", headers=new_user))
    assert n == 0  # a computation that changes nothing is not a write


# --- the middleware alone, with a slow application behind it ------------------------------------------------------

def _call(mw, path="/api/v1/money-plan", query=b"", cookie=b"session=a"):
    out: dict = {}

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(m):
        if m["type"] == "http.response.start":
            out["status"], out["headers"] = m["status"], dict(m["headers"])

    scope = {"type": "http", "method": "GET", "path": path, "query_string": query, "headers": [(b"cookie", cookie)]}
    return scope, receive, send, out


def _run_many(app, requests):
    async def go():
        mw = respcache.ResponseCacheMiddleware(app)
        outs = []

        async def one(path, query, cookie):
            scope, receive, send, out = _call(mw, path, query, cookie)
            await mw(scope, receive, send)
            outs.append(out)

        await asyncio.gather(*[one(*r) for r in requests])
        return outs

    return asyncio.run(go())


def _slow_app(counter, delay=0.3):
    async def app(scope, receive, send):
        counter.append(1)
        await asyncio.sleep(delay)
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"{}"})
    return app


def test_equal_requests_arriving_together_are_computed_once(monkeypatch, on):
    monkeypatch.setenv("HEAVY_CONCURRENCY", "6")
    calls: list[int] = []
    # an answer is kept only for a reader the application has confirmed: a token with `sub` and the same principal
    token = b"h." + base64.urlsafe_b64encode(b'{"sub": "7"}').rstrip(b"=") + b".s"
    slow = _slow_app(calls)

    async def signed_in(scope, receive, send):
        scope.setdefault("state", {})["principal"] = SimpleNamespace(id=7, timezone=None)
        await slow(scope, receive, send)

    outs = _run_many(signed_in, [("/api/v1/money-plan", b"", b"session=" + token)] * 20)
    assert len(calls) == 1 and [o["status"] for o in outs] == [200] * 20


def test_too_many_heavy_computations_get_429_with_retry_after(monkeypatch, on):
    monkeypatch.setenv("HEAVY_CONCURRENCY", "2")
    monkeypatch.setenv("HEAVY_WAIT_SECONDS", "0.05")
    calls: list[int] = []
    # different readers: nothing to share, every request needs its own computation
    outs = _run_many(_slow_app(calls, 0.4), [("/api/v1/money-plan", b"", f"session={i}".encode()) for i in range(6)])
    statuses = sorted(o["status"] for o in outs)
    assert statuses == [200, 200, 429, 429, 429, 429]
    assert all(b"retry-after" in o["headers"] for o in outs if o["status"] == 429)
    assert len(calls) == 2


def test_the_limit_frees_up_and_other_addresses_are_not_limited(monkeypatch, on):
    monkeypatch.setenv("HEAVY_CONCURRENCY", "1")
    monkeypatch.setenv("HEAVY_WAIT_SECONDS", "2")
    calls: list[int] = []
    outs = _run_many(_slow_app(calls, 0.05), [("/api/v1/money-plan", b"", f"session={i}".encode()) for i in range(4)])
    assert [o["status"] for o in outs] == [200] * 4  # they waited their turn
    outs = _run_many(_slow_app(calls, 0.05), [("/api/v1/categories", b"", f"session={i}".encode()) for i in range(4)])
    assert [o["status"] for o in outs] == [200] * 4


def test_requests_in_flight_never_exceed_the_connections_of_the_pool(monkeypatch, on):
    """Every request holds a database connection until it is answered. More requests than connections wait for each
    other (the connections are held by requests that wait for a thread, the threads by requests that wait for a
    connection) and fail after 30 s. So only REQUEST_SLOTS are let in; the rest wait a little, then get 429."""
    monkeypatch.setenv("REQUEST_SLOTS", "3")
    monkeypatch.setenv("REQUEST_WAIT_SECONDS", "0.05")
    calls: list[int] = []
    outs = _run_many(_slow_app(calls, 0.4), [("/api/v1/categories", b"", f"session={i}".encode()) for i in range(8)])
    assert sorted(o["status"] for o in outs) == [200] * 3 + [429] * 5
    assert all(b"retry-after" in o["headers"] for o in outs if o["status"] == 429)


def test_a_waiting_request_is_served_when_a_slot_frees_up(monkeypatch, on):
    monkeypatch.setenv("REQUEST_SLOTS", "2")
    monkeypatch.setenv("REQUEST_WAIT_SECONDS", "3")
    outs = _run_many(_slow_app([], 0.05), [("/api/v1/categories", b"", f"session={i}".encode()) for i in range(8)])
    assert [o["status"] for o in outs] == [200] * 8


def test_health_check_is_not_limited(monkeypatch, on):
    monkeypatch.setenv("REQUEST_SLOTS", "1")
    monkeypatch.setenv("REQUEST_WAIT_SECONDS", "0.01")
    outs = _run_many(_slow_app([], 0.2), [("/healthz", b"", b"")] * 4)
    assert [o["status"] for o in outs] == [200] * 4
