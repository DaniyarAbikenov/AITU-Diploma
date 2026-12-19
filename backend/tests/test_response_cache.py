"""app/core/respcache.py: a few seconds of memory for heavy reads, never across readers and never across a write."""
import pytest
from sqlalchemy import event

from app.core import respcache
from app.core.db import engine
from tests.conftest import API


@pytest.fixture()
def on(monkeypatch):
    monkeypatch.setenv("RESPONSE_CACHE_SECONDS", "30")
    respcache.clear()
    yield
    respcache.clear()


def _warm(client, h):
    client.get(f"{API}/me", headers=h)  # the first request of a sign-in commits «last seen», which drops the memory


def _statements(client, path, headers):
    seen: list[str] = []
    listener = lambda conn, cur, stmt, *a: "cache_versions" in stmt or seen.append(stmt)  # noqa: E731  (the counters are the price of a hit)
    event.listen(engine, "before_cursor_execute", listener)
    try:
        r = client.get(f"{API}{path}", headers=headers)
    finally:
        event.remove(engine, "before_cursor_execute", listener)
    return r, len(seen)


def test_second_read_comes_from_memory_and_is_identical(client, new_user, on):
    _warm(client, new_user)
    first, n1 = _statements(client, "/money-plan", new_user)
    second, n2 = _statements(client, "/money-plan", new_user)
    assert first.status_code == 200 and second.content == first.content
    assert n1 > 0 and n2 == 0


def test_a_write_drops_the_memory_and_the_change_is_seen_at_once(client, new_user, on):
    _warm(client, new_user)
    client.get(f"{API}/money-plan", headers=new_user)
    r = client.post(f"{API}/daily-needs", headers=new_user, json={"name": "Еда", "amount": 3000})
    assert r.status_code == 201, r.text
    after, n = _statements(client, "/money-plan", new_user)
    assert n > 0 and "Еда" in after.text


def test_readers_do_not_share_answers(client, new_user, on):
    from tests.conftest import DEMO

    other = client.post(f"{API}/auth/login", json=DEMO)
    h2 = {"Authorization": f"Bearer {other.cookies['session']}"}
    client.get(f"{API}/money-plan", headers=new_user)
    _, n = _statements(client, "/money-plan", h2)
    assert n > 0


def test_reading_as_somebody_else_and_other_addresses_are_never_kept(client, new_user, on):
    for _ in range(2):
        _, n = _statements(client, "/money-plan", {**new_user, "X-View-As": "1"})
        assert n > 0
    for _ in range(2):
        _, n = _statements(client, "/accounts", new_user)
        assert n > 0  # not on the list of heavy answers


def test_off_when_the_setting_is_zero(client, new_user, monkeypatch):
    monkeypatch.setenv("RESPONSE_CACHE_SECONDS", "0")
    client.get(f"{API}/money-plan", headers=new_user)
    _, n = _statements(client, "/money-plan", new_user)
    assert n > 0


def test_a_write_of_one_person_keeps_the_answers_of_another(client, new_user, on):
    from tests.conftest import DEMO

    other = client.post(f"{API}/auth/login", json=DEMO)
    h2 = {"Authorization": f"Bearer {other.cookies['session']}"}
    _warm(client, new_user)
    _warm(client, h2)
    client.get(f"{API}/money-plan", headers=new_user)
    client.get(f"{API}/money-plan", headers=h2)
    client.post(f"{API}/daily-needs", headers=new_user, json={"name": "Еда", "amount": 3000})
    _, mine = _statements(client, "/money-plan", new_user)
    _, theirs = _statements(client, "/money-plan", h2)
    assert mine > 0 and theirs == 0


def test_the_answer_is_kept_for_hours_not_seconds_and_refresh_drops_it(client, new_user, on):
    _warm(client, new_user)
    client.get(f"{API}/money-plan", headers=new_user)
    until = [v for v in respcache._store.values()][0][0]
    import time
    assert until - time.monotonic() > 60  # not the old few seconds
    assert client.post(f"{API}/refresh", headers=new_user).status_code == 200
    _, n = _statements(client, "/money-plan", new_user)
    assert n > 0


def test_midnight_is_the_readers_own():
    assert 0 < respcache.until_midnight("Asia/Almaty") <= 86400
    assert 0 < respcache.until_midnight("Not/AZone") <= 86400


def test_opening_the_overview_does_not_drop_the_memory(client, new_user, on):
    """The screen posts /path/event and /path/sync on every open; they only pay XP and must not throw answers away."""
    _warm(client, new_user)
    client.get(f"{API}/money-plan", headers=new_user)
    client.get(f"{API}/notifications", headers=new_user)
    assert client.post(f"{API}/path/event", headers=new_user, json={"type": "visit"}).status_code == 200
    assert client.post(f"{API}/path/sync", headers=new_user).status_code == 200
    for path in ("/money-plan", "/notifications"):
        _, n = _statements(client, path, new_user)
        assert n == 0, path


def test_a_write_seen_by_another_worker_drops_the_answer_here(client, new_user, on):
    """Each worker has its own memory: the counters in the database tell this one that the answer is stale."""
    _warm(client, new_user)
    client.get(f"{API}/money-plan", headers=new_user)
    _, n = _statements(client, "/money-plan", new_user)
    assert n == 0
    me = client.get(f"{API}/me", headers=new_user).json()
    respcache._bump([me["id"]])  # what another process does after its commit; this one's memory is untouched
    _, n = _statements(client, "/money-plan", new_user)
    assert n > 0
    _, n = _statements(client, "/money-plan", new_user)
    assert n == 0


def test_a_change_of_shared_data_drops_everybodys_answers(client, new_user, on):
    _warm(client, new_user)
    client.get(f"{API}/money-plan", headers=new_user)
    respcache._bump([None])
    _, n = _statements(client, "/money-plan", new_user)
    assert n > 0


def test_the_answer_says_whether_memory_served_it(client, new_user, on):
    _warm(client, new_user)
    first = client.get(f"{API}/money-plan", headers=new_user)
    second = client.get(f"{API}/money-plan", headers=new_user)
    assert first.headers["x-cache"] == "miss" and second.headers["x-cache"] == "hit"
    assert "x-cache" not in client.get(f"{API}/accounts", headers=new_user).headers


def test_every_cached_address_is_a_real_route():
    """A typo in the list means an endpoint is silently never kept (the assistant and the banner once were)."""
    from app.main import app

    routes = {path for path, ops in app.openapi()["paths"].items() if "get" in ops}
    assert [p for p in respcache.CACHED if p not in routes] == []


def test_other_cookies_do_not_split_the_memory(client, new_user, on):
    """A cookie that changes on every visit (not the session) must not give each visit its own cache key."""
    token = new_user["Authorization"].split(" ", 1)[1]
    client.cookies.set("session", token)
    _warm(client, new_user)
    seen = []
    for i in range(3):
        r = client.get(f"{API}/money-plan", headers={"Cookie": f"session={token}; _ga=visit{i}"})
        seen.append(r.headers.get("x-cache"))
    assert seen == ["miss", "hit", "hit"], seen
