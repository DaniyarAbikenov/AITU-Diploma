"""Memory for the heavy read-only answers of a screen: kept until something changes, not for a few seconds.

An answer lives until the end of the reader's own day (their time zone) or until the reader's data change: any commit
that touches rows of this person (an operation, a daily need, a payment…) drops only their answers; a change of shared
data (rates, system variables) drops everybody's. A new day makes a new answer by itself, and `POST /refresh` is the
button «Обновить данные». The store is the memory of this process (one uvicorn process in production); with REDIS_URL the answers are also
kept in Redis for all instances (core/respshared.py), and what is stale is still decided by the counters in the database.

Older notes, still true:

One screen asks for about thirty things at once and again after every focus or change of tab; each heavy answer
(money plan, cards, forecast, obligations) rebuilds the whole picture from the database. The same person with the same
session asking the same address within RESPONSE_CACHE_SECONDS gets the bytes of the first answer, and requests that
arrive while the first is still being built wait for it instead of building it again.

Safety: the key is the credentials of the request (cookie, Authorization) plus the address, so nobody sees another
reader's answer; reading as another user (X-View-As, which is journaled on every read) is never cached; any write
(a request other than GET, or a commit of any session of this process that changes data) throws everything away, and an answer built
while a write happened is not kept. An answer that sets a cookie or is not a plain 200 is not kept either. Without a
shared store each worker has its own memory, which only makes the delay per worker. Off when the setting is 0.

The same place keeps the server from being run dry: heavy answers are built by few at a time and no more requests are let
in than the pool has connections; the others wait a little and then get 429 with Retry-After instead of an error 500."""
import asyncio
import base64
import json
import logging
import os
import time
from datetime import datetime, timedelta
from http.cookies import SimpleCookie
from zoneinfo import ZoneInfo

from sqlalchemy import event, inspect, text
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core import lang, respshared
from app.core.db import engine
from app.core.errors import problem
from app.core.timing import request_now

log = logging.getLogger(__name__)

CACHED = ("/api/v1/money-plan", "/api/v1/insights", "/api/v1/insights/smart", "/api/v1/forecast/balance",
          "/api/v1/forecast/month-end", "/api/v1/resilience", "/api/v1/obligations",
          "/api/v1/savings-start", "/api/v1/notifications", "/api/v1/assistant/messages", "/api/v1/assistant/plan", "/api/v1/capital",
          "/api/v1/goals", "/api/v1/challenge", "/api/v1/stories/banner")
# POSTs the screen sends on every open that only pay XP (ProgressAward): they change none of the answers above
QUIET_POSTS = ("/api/v1/path/event", "/api/v1/path/sync")
# the answers that rebuild the whole picture of a person: only a few are built at a time
HEAVY = ("/api/v1/money-plan", "/api/v1/insights", "/api/v1/insights/smart", "/api/v1/forecast/balance",
         "/api/v1/forecast/month-end", "/api/v1/resilience", "/api/v1/obligations", "/api/v1/savings-start")
# a POST that only computes: heavy, and not a write that throws the memory away
COMPUTE_POSTS = ("/api/v1/scenarios/run",)
MAX_ENTRIES = 300
MAX_KEEP_SECONDS = 2 * 3600  # a safety net on top of the counters: nothing is kept longer than this

# read per call, not at import: tests and the admin can change it
def seconds() -> float:
    try:
        return float(os.getenv("RESPONSE_CACHE_SECONDS", "8"))
    except ValueError:
        return 0.0


def _setting(name: str, default: float, least: float) -> float:
    try:
        return max(least, float(os.getenv(name, str(default))))
    except ValueError:
        return default


def heavy_slots() -> int:
    return int(_setting("HEAVY_CONCURRENCY", 6, 1))


def heavy_wait() -> float:
    return _setting("HEAVY_WAIT_SECONDS", 2, 0)


def request_slots() -> int:
    """How many requests may be in flight at once: fewer than the connections of the pool (10 + 20, app/core/db.py)."""
    return int(_setting("REQUEST_SLOTS", 24, 1))


def request_wait() -> float:
    return _setting("REQUEST_WAIT_SECONDS", 5, 0)


_gates: dict[str, tuple[object, int, asyncio.Semaphore]] = {}


def _semaphore(name: str, size: int) -> asyncio.Semaphore:
    """One semaphore per event loop and per size (the size is read from the environment on every call)."""
    loop = asyncio.get_running_loop()
    gate = _gates.get(name)
    if gate is None or gate[0] is not loop or gate[1] != size:
        gate = _gates[name] = (loop, size, asyncio.Semaphore(size))
    return gate[2]


async def _through(gate: asyncio.Semaphore, wait: float, app, scope, receive, send) -> None:
    """Runs `app` when the gate has room; after `wait` seconds without room answers 429."""
    try:
        await asyncio.wait_for(gate.acquire(), wait)
    except TimeoutError:
        response = problem(429, "Сервер занят", "Сейчас много запросов. Повторите через несколько секунд.")
        response.headers["Retry-After"] = str(max(1, int(wait) + 1))
        return await response(scope, receive, send)
    try:
        await app(scope, receive, send)
    finally:
        gate.release()


_version = 0
_store: dict[tuple, tuple[float, list[dict], int | None, tuple[int, int]]] = {}  # key -> (until, answer, reader, counters)
_building: dict[tuple, asyncio.Lock] = {}


# Several web workers each keep their own memory, so «what is stale» lives in the database: a counter per reader and
# one for shared data. An answer is kept with the counters it was built under and served only while they are the same.
def _vkey(user_id: int | None) -> str:
    return "g" if user_id is None else f"u{user_id}"


_local_counters: dict[str, int] = {}  # SQLite (local run, tests) is one process: no table, no extra writes there


def _shared_db() -> bool:
    return engine.dialect.name != "sqlite"


def versions(user_id: int) -> tuple[int, int]:
    """(shared, this reader's): moves whenever data that matter for answers change, in any worker."""
    if not _shared_db():
        return _local_counters.get("g", 0), _local_counters.get(_vkey(user_id), 0)
    try:
        with engine.connect() as conn:
            rows = dict(conn.execute(text("SELECT key, version FROM cache_versions WHERE key IN (:g, :u)"),
                                     {"g": _vkey(None), "u": _vkey(user_id)}).all())
    except Exception:  # no table or no database: never claim «unchanged»
        log.exception("respcache: cannot read versions")
        return (-1, time.monotonic_ns())
    return rows.get("g", 0), rows.get(_vkey(user_id), 0)


def generation(user_id: int) -> tuple[int, int]:
    """For the checks that only look at data (the XP sync): equal twice means nothing changed in between."""
    return versions(user_id)


def _bump(owners) -> None:
    if not _shared_db():
        for uid in owners:
            _local_counters[_vkey(uid)] = _local_counters.get(_vkey(uid), 0) + 1
        return
    try:
        with engine.begin() as conn:
            for uid in owners:
                conn.execute(text("INSERT INTO cache_versions (key, version) VALUES (:k, 1) "
                                  "ON CONFLICT (key) DO UPDATE SET version = cache_versions.version + 1"),
                             {"k": _vkey(uid)})
    except Exception:
        log.exception("respcache: cannot move versions")  # this worker still drops its own answers below


def clear(user_id: int | None = None) -> None:
    """Drops the answers of one reader, or of everybody without an id, in this worker and, by the counters, in all."""
    global _version
    _version += 1
    _bump([user_id])
    _drop_local(user_id)


def _drop_local(user_id: int | None) -> None:
    if user_id is None:
        _store.clear()
        return
    for k in [k for k, e in _store.items() if e[2] == user_id or e[2] is None]:
        del _store[k]


def until_midnight(tz: str | None) -> float:
    """Seconds to the end of the reader's day: the answer of a day is not kept into the next one."""
    try:
        now = datetime.now(ZoneInfo(tz or "Asia/Almaty"))
    except Exception:
        now = datetime.now(ZoneInfo("Asia/Almaty"))
    end = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return max(1.0, (end - now).total_seconds())


# what a read may store on its own without changing any answer of the list above: the forecast saves its run and the
# month score, the savings stream creates its messages, a sign-in notes when the person was last seen
SELF_WRITES = {"ForecastRun", "ResilienceSnapshot", "AssistantMessage", "AuditLog", "ProgressAward"}


def _matters(obj) -> bool:
    name = type(obj).__name__
    if name in SELF_WRITES:
        return False
    if name == "User":
        changed = {a.key for a in inspect(obj).attrs if a.history.has_changes()}
        return bool(changed - {"last_seen_at"})
    return True


def _owner(obj) -> int | None:
    """Whose data a row is; None for shared data (rates, variables, features): that drops everybody's answers."""
    if type(obj).__name__ == "User":
        return obj.id
    uid = getattr(obj, "user_id", None)
    return uid if isinstance(uid, int) else None


@event.listens_for(Session, "after_flush")
def _flushed(session, _ctx) -> None:
    for o in (*session.new, *session.dirty, *session.deleted):
        if _matters(o):
            session.info.setdefault("respcache_dirty", set()).add(_owner(o))
            session.info.setdefault("respcache_types", set()).add(type(o).__name__)


@event.listens_for(Session, "after_commit")
def _committed(session) -> None:
    global _version
    owners = session.info.pop("respcache_dirty", None)
    types = session.info.pop("respcache_types", None)
    if owners:
        now = request_now()
        if now is not None and now[0] == "GET":  # a read that changes data empties the memory of its reader on every open
            log.warning("a GET %s changed data and dropped the memory of its reader: %s", now[1], sorted(types or ()))
        _version += 1
        everyone = None in owners
        _bump([None] if everyone else owners)
        for uid in ([None] if everyone else owners):
            _drop_local(uid)


@event.listens_for(Session, "after_soft_rollback")
def _rolled_back(session, _prev) -> None:
    session.info.pop("respcache_dirty", None)
    session.info.pop("respcache_types", None)


def _tagged(message: dict, how: bytes) -> dict:
    """The answer with `X-Cache: hit|miss`: the network tab of the browser shows at once whether memory served it."""
    if message.get("type") != "http.response.start":
        return message
    return {**message, "headers": [*message["headers"], (b"x-cache", how)]}


def _token(headers) -> str | None:
    """The credential of a request: a bearer token or the session cookie. Other cookies (they may change on every
    visit) are not part of who is asking."""
    auth = headers.get(b"authorization")
    if auth and auth[:7].lower() == b"bearer ":
        return auth[7:].decode("latin-1")
    if headers.get(b"cookie"):
        jar = SimpleCookie()
        try:
            jar.load(headers[b"cookie"].decode("latin-1"))
        except Exception:
            return None
        for name in ("__Host-session", "session"):
            if name in jar:
                return jar[name].value
    return None


def _reader(headers) -> int | None:
    """The user id a request claims (the `sub` of its token, not verified here): which counters to compare."""
    token = _token(headers)
    try:
        body = token.split(".")[1]
        return int(json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))["sub"])
    except Exception:
        return None


class ResponseCacheMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        method = scope["method"]
        if method not in ("GET", "HEAD", "OPTIONS"):
            if scope["path"] in QUIET_POSTS:
                return await self._admitted(scope, receive, send)
            if method == "POST" and scope["path"] in COMPUTE_POSTS:
                return await self._limited(scope, receive, send)
            try:
                await self._admitted(scope, receive, send)
            finally:  # also when the write failed half way
                who = scope.get("state", {}).get("principal")
                clear(getattr(who, "id", None))
            return
        ttl = seconds()
        headers = {k: v for k, v in scope["headers"]}
        if (method != "GET" or ttl <= 0 or scope["path"] not in CACHED or b"x-view-as" in headers
                or not (headers.get(b"cookie") or headers.get(b"authorization"))):
            return await self._limited(scope, receive, send)
        token = _token(headers)
        if token is None:
            return await self._limited(scope, receive, send)
        key = (scope["path"], scope.get("query_string", b""), token, lang.current())  # texts differ by language
        reader = _reader(headers)  # unverified, only to pick the counters; the answer is kept only if it proves right
        hit = await self._hit(key)
        if hit is None:
            lock = _building.setdefault(key, asyncio.Lock())
            async with lock:
                hit = await self._hit(key)  # built by the request that held the lock
                if hit is None:
                    return await self._build(scope, receive, send, key, ttl, reader)
        for message in hit:
            await send(_tagged(message, b"hit"))

    async def _limited(self, scope, receive, send):
        """A heavy address is built by few at a time; any other goes straight to the admission of requests."""
        if scope["path"] not in HEAVY + COMPUTE_POSTS or (scope["method"] != "GET" and scope["path"] not in COMPUTE_POSTS):
            return await self._admitted(scope, receive, send)
        await _through(_semaphore("heavy", heavy_slots()), heavy_wait(), self._admitted, scope, receive, send)

    async def _admitted(self, scope, receive, send):
        """A request holds a database connection until it is answered, so no more requests than connections are let
        in. Waiting costs nothing (no thread, no connection); the health check is never held back."""
        if not scope["path"].startswith("/api/"):
            return await self.app(scope, receive, send)
        await _through(_semaphore("request", request_slots()), request_wait(), self.app, scope, receive, send)

    @staticmethod
    async def _hit(key):
        entry = _store.get(key)
        if entry is None and respshared.url():  # built by another instance? the counters below decide if it is still true
            remote = await run_in_threadpool(respshared.get, key)
            if remote is not None:
                entry = _store[key] = (time.monotonic() + remote[0], *remote[1:])
        if entry and entry[0] > time.monotonic():
            uid = entry[2]
            now = await run_in_threadpool(versions, uid) if uid is not None else None
            if now == entry[3]:
                return entry[1]
            log.warning("memory dropped %s: the counters moved %s -> %s", key[0], entry[3], now)
        elif entry:
            log.warning("memory dropped %s: it expired", key[0])
        _store.pop(key, None)
        return None

    async def _build(self, scope, receive, send, key, ttl, reader):
        started, messages = _version, []
        counters = await run_in_threadpool(versions, reader) if reader is not None else None  # before the answer is built

        async def capture(message):
            messages.append(message)

        await self._limited(scope, receive, capture)
        start = messages[0] if messages else {}
        plain = (start.get("status") == 200 and not scope.get("state", {}).get("set_cookies")
                 and all(k.lower() != b"set-cookie" for k, _ in start.get("headers", ())))
        who = scope.get("state", {}).get("principal")
        keep = plain and started == _version and counters is not None and getattr(who, "id", None) == reader
        if not keep:
            log.warning("answer of %s not kept: %s", key[0], "not a plain 200" if not plain else
                        "something was written meanwhile (%s -> %s)" % (started, _version) if started != _version else
                        "the reader is unknown (%s, principal %s)" % (reader, getattr(who, "id", None)))
        if keep:
            now = time.monotonic()
            for k in [k for k, e in _store.items() if e[0] <= now]:
                del _store[k]
            if len(_store) >= MAX_ENTRIES:
                _store.pop(next(iter(_store)))
            kept = [{**m, "headers": list(m["headers"])} if "headers" in m else m for m in messages]
            lifetime = min(until_midnight(getattr(who, "timezone", None)), MAX_KEEP_SECONDS)
            _store[key] = (now + lifetime, kept, reader, counters)
            if respshared.url():
                await run_in_threadpool(respshared.put, key, lifetime, kept, reader, counters)
        _building.pop(key, None)
        for message in messages:
            await send(_tagged(message, b"miss"))
