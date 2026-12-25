"""A second place for the cached answers of respcache.py, shared by all web instances (REDIS_URL).

Without REDIS_URL nothing here does anything. With it, an answer built by one instance is served by the others too, so
a screen is built once per change and not once per instance. Redis never decides what is stale: the counters in
`cache_versions` do, as before (respcache.versions); an answer found here is served only if its counters are still the
current ones. Any failure of Redis is a miss: the request is answered as if the memory were empty."""
import base64
import hashlib
import json
import logging
import os
import time

log = logging.getLogger(__name__)

_cached: tuple[str, object] | None = None


def url() -> str:
    return os.getenv("REDIS_URL", "").strip()


def _client():
    """One client per URL (the setting is read per call, like the others of respcache). Short timeouts: a slow Redis
    must not be slower than building the answer."""
    global _cached
    u = url()
    if not u:
        return None
    if _cached is None or _cached[0] != u:
        import redis  # only needed when REDIS_URL is set
        _cached = (u, redis.Redis.from_url(u, socket_timeout=0.25, socket_connect_timeout=0.5, health_check_interval=30))
    return _cached[1]


def _name(key: tuple) -> str:
    return "resp:" + hashlib.sha256(repr(key).encode()).hexdigest()


def _pack(messages: list[dict]) -> list[dict]:
    out = []
    for m in messages:
        if m["type"] == "http.response.start":
            out.append({"t": "s", "status": m["status"],
                        "h": [[k.decode("latin-1"), v.decode("latin-1")] for k, v in m.get("headers", ())]})
        else:
            out.append({"t": "b", "body": base64.b64encode(m.get("body", b"")).decode(), "more": bool(m.get("more_body"))})
    return out


def _unpack(rows: list[dict]) -> list[dict]:
    out = []
    for r in rows:
        if r["t"] == "s":
            out.append({"type": "http.response.start", "status": r["status"],
                        "headers": [(k.encode("latin-1"), v.encode("latin-1")) for k, v in r["h"]]})
        else:
            out.append({"type": "http.response.body", "body": base64.b64decode(r["body"]), "more_body": r["more"]})
    return out


def get(key: tuple):
    """(seconds left, answer messages, reader, counters) or None. Blocking: call it in a thread."""
    try:
        client = _client()
        raw = client.get(_name(key)) if client else None
        if raw is None:
            return None
        row = json.loads(raw)
        left = row["exp"] - time.time()
        if left <= 0:
            return None
        return left, _unpack(row["m"]), row["reader"], tuple(row["counters"]) if row["counters"] is not None else None
    except Exception:
        log.warning("shared memory: cannot read", exc_info=True)
        return None


def put(key: tuple, seconds: float, messages: list[dict], reader: int | None, counters) -> None:
    """Blocking: call it in a thread."""
    try:
        client = _client()
        if client is None or seconds < 1:
            return
        row = {"exp": time.time() + seconds, "m": _pack(messages), "reader": reader,
               "counters": list(counters) if counters is not None else None}
        client.set(_name(key), json.dumps(row), ex=int(seconds))
    except Exception:
        log.warning("shared memory: cannot write", exc_info=True)
