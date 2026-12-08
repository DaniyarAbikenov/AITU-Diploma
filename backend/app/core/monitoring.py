"""Errors go to Sentry (or anything that speaks its protocol) only when SENTRY_DSN is set.

Nothing the SDK collects is forwarded as it is: `scrub` builds a new event from an allow-list. What leaves the server is
the error type, the frames of the traceback (file, function, line), the endpoint without ids, the method, our request id, the
numeric user id, the release and the environment. No error messages (they may quote amounts, descriptions or
addresses), no request bodies, headers, cookies, query strings, local variables or breadcrumbs."""
import logging
import os

import sentry_sdk
from sentry_sdk.integrations.dedupe import DedupeIntegration
from sentry_sdk.integrations.logging import LoggingIntegration

from app.core.config import settings

FRAME_KEYS = ("filename", "function", "module", "lineno", "colno", "in_app", "context_line", "pre_context", "post_context")
TAGS = ("route", "method", "request_id", "source", "page")


def scrub(event: dict, hint: dict) -> dict:
    record = (hint or {}).get("log_record")
    out = {k: event[k] for k in ("event_id", "timestamp", "platform", "level", "release", "environment", "sdk", "fingerprint")
           if k in event}
    values = []
    for e in (event.get("exception") or {}).get("values") or []:
        v = {"type": e.get("type"), "module": e.get("module")}
        frames = (e.get("stacktrace") or {}).get("frames")
        if frames:
            v["stacktrace"] = {"frames": [{k: f[k] for k in FRAME_KEYS if k in f} for f in frames]}
        values.append(v)
    if values:
        out["exception"] = {"values": values}
    if record is not None:
        # the template written in our code, never the formatted text with its arguments
        template = record.msg if isinstance(record.msg, str) and record.args else None
        out["logger"] = record.name
        out["message"] = template or f"log {record.levelname} in {record.name}:{record.lineno}"
    tags = {**(event.get("tags") or {}), **{k: getattr(record, k) for k in TAGS if getattr(record, k, None)}}
    out["tags"] = {k: str(v)[:200] for k, v in tags.items() if k in TAGS}
    uid = getattr(record, "user_id", None) or (event.get("user") or {}).get("id")
    if uid:
        out["user"] = {"id": str(uid)}
    return out


def route_of(scope: dict) -> str:
    """The endpoint without ids: /api/v1/goals/{id}. Every part with a digit is one, except the API version."""
    parts = scope.get("path", "").split("/")
    return "/".join("{id}" if p != "v1" and any(c.isdigit() for c in p) else p[:60] for p in parts)


def init() -> bool:
    dsn = os.getenv("SENTRY_DSN", "").strip()
    if not dsn:
        return False
    sentry_sdk.init(
        dsn=dsn,
        environment="production" if settings.production else "development",
        release=os.getenv("APP_VERSION") or None,
        server_name="backend",
        default_integrations=False,
        auto_enabling_integrations=False,
        integrations=[LoggingIntegration(level=None, event_level=logging.ERROR), DedupeIntegration()],
        send_default_pii=False,
        include_local_variables=False,
        max_request_body_size="never",
        max_breadcrumbs=0,
        before_send=scrub,
        send_client_reports=False,
        auto_session_tracking=False,
    )
    return True
