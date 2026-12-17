"""A few seconds of memory for the heavy read-only answers of a screen.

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

from sqlalchemy import event, inspect
from sqlalchemy.orm import Session

CACHED = ("/api/v1/money-plan", "/api/v1/insights", "/api/v1/insights/smart", "/api/v1/forecast/balance",
          "/api/v1/obligations", "/api/v1/savings-start")
MAX_ENTRIES = 300

# read per call, not at import: tests and the admin can change it
def seconds() -> float:
    try:
        return float(os.getenv("RESPONSE_CACHE_SECONDS", "8"))
    except ValueError:
        return 0.0


_version = 0
_store: dict[tuple, tuple[float, list[dict]]] = {}
_building: dict[tuple, asyncio.Lock] = {}


def clear() -> None:
    global _version
    _version += 1
    _store.clear()


# what a read may store on its own without changing any answer of the list above: the forecast saves its run and the
# month score, the savings stream creates its messages, a sign-in notes when the person was last seen
SELF_WRITES = {"ForecastRun", "ResilienceSnapshot", "AssistantMessage"}


def _matters(obj) -> bool:
    name = type(obj).__name__
    if name in SELF_WRITES:
        return False
    if name == "User":
        changed = {a.key for a in inspect(obj).attrs if a.history.has_changes()}
        return bool(changed - {"last_seen_at"})
    return True


@event.listens_for(Session, "after_flush")
def _flushed(session, _ctx) -> None:
    if any(_matters(o) for o in (*session.new, *session.dirty, *session.deleted)):
        session.info["respcache_dirty"] = True


@event.listens_for(Session, "after_commit")
def _committed(session) -> None:
    if session.info.pop("respcache_dirty", False):
        clear()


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
            try:
                await self.app(scope, receive, send)
            finally:
                clear()  # also when the write failed half way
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
            for k in [k for k, (until, _) in _store.items() if until <= now]:
                del _store[k]
            if len(_store) >= MAX_ENTRIES:
                _store.pop(next(iter(_store)))
            _store[key] = (now + ttl, [{**m, "headers": list(m["headers"])} if "headers" in m else m for m in messages])
        _building.pop(key, None)
        for message in messages:
            await send(message)
