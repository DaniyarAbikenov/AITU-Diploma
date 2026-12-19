"""Where the time of a request goes. Every request is measured (total, time inside the database, number of queries,
how many other requests were in flight when it started); a slow one is logged as one line, and with SERVER_TIMING=1 the
answer carries a `Server-Timing` header that the network tab of a browser shows. Plain ASGI, nothing is buffered.

«total − db» is Python work plus waiting: for the processor (one core runs one thing at a time) or for a free thread.
A high `inflight` with a small `db` is the signature of requests queueing behind each other, not of a slow query."""
import logging
import os
import time
from contextvars import ContextVar

from sqlalchemy import event

from app.core import logs
from app.core.db import engine
from app.core.monitoring import route_of

log = logging.getLogger("app.slow")
_current: ContextVar["_Meter | None"] = ContextVar("request_meter", default=None)
_inflight = 0


def slow_ms() -> float:
    try:
        return float(os.getenv("SLOW_REQUEST_MS", "1000"))
    except ValueError:
        return 1000.0


def header_on() -> bool:
    return os.getenv("SERVER_TIMING", "0") == "1"


class _Meter:
    __slots__ = ("db", "queries", "method", "path")

    def __init__(self, method="", path=""):
        self.db, self.queries, self.method, self.path = 0.0, 0, method, path


def request_now() -> tuple[str, str] | None:
    """(method, path) of the request this code runs for, when there is one."""
    m = _current.get()
    return (m.method, m.path) if m is not None else None


@event.listens_for(engine, "before_cursor_execute")
def _before(conn, cursor, statement, parameters, context, executemany):
    context._t0 = time.perf_counter()


@event.listens_for(engine, "after_cursor_execute")
def _after(conn, cursor, statement, parameters, context, executemany):
    meter = _current.get()
    if meter is not None and hasattr(context, "_t0"):
        meter.db += time.perf_counter() - context._t0
        meter.queries += 1


class TimingMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        global _inflight
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        meter, started, status = _Meter(scope.get("method", ""), route_of(scope)), time.perf_counter(), 0
        _inflight += 1
        peers = _inflight - 1
        token = _current.set(meter)
        cache = b""

        async def send_timed(message):
            nonlocal status, cache
            if message["type"] == "http.response.start":
                status = message["status"]
                cache = next((v for k, v in message["headers"] if k == b"x-cache"), b"")
                if header_on():
                    total = (time.perf_counter() - started) * 1000
                    value = (f'app;dur={total:.0f}, db;dur={meter.db * 1000:.0f};desc="{meter.queries} queries", '
                             f'peers;desc="{peers}"')
                    message = {**message, "headers": [*message["headers"], (b"server-timing", value.encode())]}
            await send(message)

        try:
            await self.app(scope, receive, send_timed)
        finally:
            _inflight -= 1
            _current.reset(token)
            total = (time.perf_counter() - started) * 1000
            actor = (scope.get("state") or {}).get("actor") or {}
            logs.ACCESS.info("%s %s %s %.0f ms", scope.get("method"), route_of(scope) or scope["path"], status, total,
                             extra={"route": route_of(scope) or scope["path"], "method": scope.get("method"), "status": status,
                                    "ms": round(total), "db_ms": round(meter.db * 1000), "queries": meter.queries,
                                    "cache": cache.decode() or None, "user_id": actor.get("id"),
                                    "request_id": (scope.get("state") or {}).get("request_id")})
            if total >= slow_ms():
                log.warning("slow %s %s -> %s: total %.0f ms, db %.0f ms in %d queries, python+wait %.0f ms, "
                            "%d other requests in flight, cache %s", scope.get("method"), route_of(scope) or scope["path"],
                            status, total, meter.db * 1000, meter.queries, total - meter.db * 1000, peers,
                            cache.decode() or "-")
