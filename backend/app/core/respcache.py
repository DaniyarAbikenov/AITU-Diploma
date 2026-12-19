"""Memory for the heavy read-only answers of a screen: kept until something changes, not for a few seconds.

An answer lives until the end of the reader's own day (their time zone) or until the reader's data change: any commit
that touches rows of this person (an operation, a daily need, a payment…) drops only their answers; a change of shared
data (rates, system variables) drops everybody's. A new day makes a new answer by itself, and `POST /refresh` is the
button «Обновить данные». The store is the memory of this process (one uvicorn process in production); `get`/`put`/`drop`
are the whole interface, so another store can replace it.

Older notes, still true:

One screen asks for about thirty things at once and again after every focus or change of tab; each heavy answer
(money plan, cards, forecast, obligations) rebuilds the whole picture from the database. The same person with the same
session asking the same address within RESPONSE_CACHE_SECONDS gets the bytes of the first answer, and requests that
arrive while the first is still being built wait for it instead of building it again.

Safety: the key is the credentials of the request (cookie, Authorization) plus the address, so nobody sees another
reader's answer; reading as another user (X-View-As, which is journaled on every read) is never cached; any write
(a request other than GET, or a commit of any session of this process that changes data) throws everything away, and an answer built
while a write happened is not kept. An answer that sets a cookie or is not a plain 200 is not kept either. Without a
shared store each worker has its own memory, which only makes the delay per worker. Off when the setting is 0."""
import asyncio
import os
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import event, inspect
from sqlalchemy.orm import Session

CACHED = ("/api/v1/money-plan", "/api/v1/insights", "/api/v1/insights/smart", "/api/v1/forecast/balance",
          "/api/v1/forecast/month-end", "/api/v1/resilience", "/api/v1/smart", "/api/v1/obligations",
          "/api/v1/savings-start", "/api/v1/notifications", "/api/v1/messages", "/api/v1/plan", "/api/v1/capital",
          "/api/v1/goals", "/api/v1/challenge", "/api/v1/banner")
# POSTs the screen sends on every open that only pay XP (ProgressAward): they change none of the answers above
QUIET_POSTS = ("/api/v1/path/event", "/api/v1/path/sync")
MAX_ENTRIES = 300

# read per call, not at import: tests and the admin can change it
def seconds() -> float:
    try:
        return float(os.getenv("RESPONSE_CACHE_SECONDS", "8"))
    except ValueError:
        return 0.0


_version = 0
_store: dict[tuple, tuple[float, list[dict], int | None]] = {}  # key -> (valid until, answer, reader)
_building: dict[tuple, asyncio.Lock] = {}


_global_gen = 0
_user_gen: dict[int, int] = {}


def generation(user_id: int) -> tuple[int, int]:
    """Changes whenever this person's data (or shared data) change; other readers' writes do not move it. Lets a
    heavy check that only looks at data (the XP sync) know that nothing happened since its last run."""
    return _global_gen, _user_gen.get(user_id, 0)


def clear(user_id: int | None = None) -> None:
    """Drops the answers of one reader, or of everybody without an id."""
    global _version, _global_gen
    _version += 1
    if user_id is None:
        _global_gen += 1
        _store.clear()
        return
    _user_gen[user_id] = _user_gen.get(user_id, 0) + 1
    for k in [k for k, (_, _, uid) in _store.items() if uid == user_id or uid is None]:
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


@event.listens_for(Session, "after_commit")
def _committed(session) -> None:
    owners = session.info.pop("respcache_dirty", None)
    if owners:
        if None in owners:
            clear()
        for uid in owners:
            clear(uid)


@event.listens_for(Session, "after_soft_rollback")
def _rolled_back(session, _prev) -> None:
    session.info.pop("respcache_dirty", None)


class ResponseCacheMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        method = scope["method"]
        if method not in ("GET", "HEAD", "OPTIONS"):
            if scope["path"] in QUIET_POSTS:
                return await self.app(scope, receive, send)
            try:
                await self.app(scope, receive, send)
            finally:  # also when the write failed half way
                who = scope.get("state", {}).get("principal")
                clear(getattr(who, "id", None))
            return
        ttl = seconds()
        headers = {k: v for k, v in scope["headers"]}
        if (method != "GET" or ttl <= 0 or scope["path"] not in CACHED or b"x-view-as" in headers
                or not (headers.get(b"cookie") or headers.get(b"authorization"))):
            return await self.app(scope, receive, send)
        key = (scope["path"], scope.get("query_string", b""), headers.get(b"cookie"), headers.get(b"authorization"))
        hit = self._hit(key)
        if hit is None:
            lock = _building.setdefault(key, asyncio.Lock())
            async with lock:
                hit = self._hit(key)  # built by the request that held the lock
                if hit is None:
                    return await self._build(scope, receive, send, key, ttl)
        for message in hit:
            await send({**message, "headers": list(message["headers"])} if "headers" in message else message)

    @staticmethod
    def _hit(key):
        entry = _store.get(key)
        if entry and entry[0] > time.monotonic():
            return entry[1]
        _store.pop(key, None)
        return None

    async def _build(self, scope, receive, send, key, ttl):
        started, messages = _version, []

        async def capture(message):
            messages.append(message)

        await self.app(scope, receive, capture)
        start = messages[0] if messages else {}
        plain = (start.get("status") == 200 and not scope.get("state", {}).get("set_cookies")
                 and all(k.lower() != b"set-cookie" for k, _ in start.get("headers", ())))
        if plain and started == _version:
            now = time.monotonic()
            who = scope.get("state", {}).get("principal")
            for k in [k for k, (until, _, _) in _store.items() if until <= now]:
                del _store[k]
            if len(_store) >= MAX_ENTRIES:
                _store.pop(next(iter(_store)))
            kept = [{**m, "headers": list(m["headers"])} if "headers" in m else m for m in messages]
            _store[key] = (now + until_midnight(getattr(who, "timezone", None)), kept, getattr(who, "id", None))
        _building.pop(key, None)
        for message in messages:
            await send(message)
