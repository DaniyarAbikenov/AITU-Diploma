"""The error log. A person gets a short sentence and a code; the administrator gets the traceback, the endpoint, who it
happened to and the context (in the answer itself and in /admin → «Ошибки»).

What is never written: request bodies, headers, cookies, local variables, passwords, tokens, long numbers (cards, IIN),
and any text of an exception raised while a statement was read (`/imports`): there only its type and the code places stay.
Everything that is written passes through `scrub`."""
import asyncio
import hashlib
import logging
import os
import re
import time
import traceback
from collections import deque
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qsl

from sqlalchemy import delete, func, select

from app.core.config import settings
from app.core.db import SessionLocal
from app.core.monitoring import route_of
from app.models import ErrorLog

log = logging.getLogger("app.errorlog")

# a refused request worth a line (the rest is noise: signed out, not found, too many requests)
LOGGED_CLIENT_STATUSES = {400, 403, 409, 413, 422}
SECRET_KEY = r"(?:password|passwd|pwd|token|secret|authorization|cookie|api[_-]?key|csrf|session|jwt|otp|iin|card|iban|cvv)"
RULES = (
    (re.compile(r"eyJ[A-Za-z0-9_\-]{4,}\.[A-Za-z0-9_\-]{4,}\.[A-Za-z0-9_\-]*"), "[токен]"),
    (re.compile(r"(?i)\b(?:bearer|basic)\s+[A-Za-z0-9._~+/=\-]{8,}"), "[токен]"),
    (re.compile(rf"(?i)(\b[\w.-]*{SECRET_KEY}[\w.-]*\b[\"']?\s*[:=]\s*[\"']?)[^\s,\"'&)}}\]]+"), r"\1[скрыто]"),
    (re.compile(r"\b(?:\d[ -]?){12,}\b"), "[число]"),  # a card, an IIN, an account
    (re.compile(r"\b[A-Z]{2}\d{2}[A-Z0-9]{14,30}\b"), "[счёт]"),  # IBAN
)
MAX_MESSAGE, MAX_STACK, MAX_QUERY = 1000, 12000, 400
PER_MINUTE = 120  # a storm of one failure must not fill the table
_stamps: deque[float] = deque()
_writes = 0


def scrub(text: str | None, limit: int = MAX_MESSAGE) -> str | None:
    if not text:
        return None
    for secret in (settings.smtp_password, settings.jwt_secret):  # what this server knows is a secret
        if len(secret) >= 4:
            text = text.replace(secret, "[скрыто]")
    for rx, repl in RULES:
        text = rx.sub(repl, text)
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _hide_values(query: bytes | str) -> str | None:
    raw = query.decode("latin-1") if isinstance(query, bytes) else query
    if not raw:
        return None
    pairs = []
    for k, v in parse_qsl(raw, keep_blank_values=True)[:20]:
        secret = re.search(SECRET_KEY, k, re.I)
        pairs.append(f"{k[:40]}={'[скрыто]' if secret else (scrub(v, 80) or '')}")
    return "&".join(pairs)[:MAX_QUERY] or None


def _sensitive_path(path: str) -> bool:
    """Where an exception message may quote the contents of a bank statement."""
    return "/imports" in path or "/statement" in path


def format_stack(exc: BaseException, hide_messages: bool) -> str:
    """The traceback of the whole chain, the last frame first as Python prints it. Source lines are the code, never data;
    messages are scrubbed, or dropped where they may quote a statement."""
    chain: list[BaseException] = []
    e: BaseException | None = exc
    while e is not None and len(chain) < 4 and e not in chain:
        chain.append(e)
        e = e.__cause__ or (None if e.__suppress_context__ else e.__context__)
    parts = []
    for item in reversed(chain):
        summary = traceback.extract_tb(item.__traceback__)[-25:]
        if hide_messages:  # the places only: a line of code may hold a literal that is somebody's text
            frames = "".join(f'  File "{f.filename}", line {f.lineno}, in {f.name}\n' for f in summary)
        else:
            frames = scrub("".join(traceback.format_list(summary)), MAX_STACK) or ""
        msg = "" if hide_messages else (scrub(str(item), 300) or "")
        parts.append(f"Traceback (most recent call last):\n{frames}{type(item).__name__}{': ' + msg if msg else ''}")
    return "\n\nThe above exception was the cause of:\n\n".join(parts)[-MAX_STACK:]


def _fingerprint(exc: BaseException | None, route: str | None, status: int, name: str | None = None) -> str:
    where = ""
    if exc is not None and exc.__traceback__ is not None:
        frames = traceback.extract_tb(exc.__traceback__)
        ours = [f for f in frames if "/app/" in f.filename.replace("\\", "/")] or frames
        if ours:
            where = f"{ours[-1].filename.rsplit('/', 1)[-1]}:{ours[-1].name}"
    kind = type(exc).__name__ if exc is not None else (name or str(status))
    return hashlib.sha1(f"{kind}|{route}|{where}".encode()).hexdigest()[:16]


def _room() -> bool:
    now = time.monotonic()
    while _stamps and now - _stamps[0] > 60:
        _stamps.popleft()
    if len(_stamps) >= PER_MINUTE:
        return False
    _stamps.append(now)
    return True


def keep_days() -> int:
    try:
        with SessionLocal() as db:
            from app.services import sysvars
            return max(1, min(365, int(sysvars.get(db, "errors.keep_days", 30))))
    except Exception:
        return 30


def prune(db, days: int | None = None, cap: int = 20000) -> int:
    """Old rows go; the table also never grows past `cap`. Commits."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=days or 30)
    n = db.execute(delete(ErrorLog).where(ErrorLog.at < cutoff)).rowcount or 0
    total = db.scalar(select(func.count(ErrorLog.id))) or 0
    if total > cap:
        edge = db.scalar(select(ErrorLog.id).order_by(ErrorLog.id.desc()).offset(cap).limit(1))
        if edge:
            n += db.execute(delete(ErrorLog).where(ErrorLog.id <= edge)).rowcount or 0
    db.commit()
    return n


def ensure_variables(db) -> None:
    from app.services import sysvars
    if sysvars.get(db, "errors.keep_days") is None:
        sysvars.put(db, "errors.keep_days", 30, None, category="threshold", title_ru="Сколько дней хранить журнал ошибок", unit="дн.")
        db.commit()


def record(scope: dict, exc: BaseException | None, status: int, *, source: str = "backend", error_type: str | None = None,
           message: str | None = None, stack: str | None = None, extra: dict | None = None) -> ErrorLog | None:
    """Writes one row (own session: the failed request's transaction is rolled back). Never raises."""
    global _writes
    try:
        if status < 500 and status not in LOGGED_CLIENT_STATUSES:
            return None
        if not _room():
            return None
        state = scope.get("state") or {}
        actor = state.get("actor") or {}
        path = scope.get("path") or ""
        hide = _sensitive_path(path)
        route = route_of(scope) if path else None
        headers = dict(scope.get("headers") or [])
        ctx = {k: v for k, v in {
            "content_type": (headers.get(b"content-type") or b"").decode("latin-1")[:80] or None,
            "content_length": (headers.get(b"content-length") or b"").decode("latin-1")[:12] or None,
            "user_agent": (headers.get(b"user-agent") or b"").decode("latin-1")[:200] or None,
            "version": os.getenv("APP_VERSION") or None,
            "environment": "production" if settings.production else "development",
            "endpoint": getattr(scope.get("endpoint"), "__name__", None),
            **(extra or {}),
        }.items() if v}
        row = ErrorLog(
            request_id=state.get("request_id"), source=source, level="error" if status >= 500 else "warn", status=status,
            error_type=(error_type or (type(exc).__name__ if exc is not None else "Error"))[:120],
            message=None if hide else scrub(message if message is not None else (str(exc) if exc is not None else None)),
            route=route and route[:200], method=scope.get("method"), path=scrub(path, 300) if path else None,
            query=_hide_values(scope.get("query_string") or b""), actor_id=actor.get("id"), actor_role=actor.get("role"),
            impersonator_id=actor.get("imp"), fingerprint=_fingerprint(exc, route, status, error_type),
            stack=stack if stack is not None else (format_stack(exc, hide) if exc is not None else None), context=ctx or None)
        with SessionLocal() as db:
            db.add(row)
            db.commit()
            db.refresh(row)
            db.expunge(row)
            _writes += 1
            if _writes % 200 == 0:
                prune(db, keep_days())
        return row
    except Exception:  # the log must never break the answer it describes
        log.exception("could not write the error log row")
        return None


async def capture(scope: dict, exc: BaseException | None, status: int, **kw) -> ErrorLog | None:
    if status < 500 and status not in LOGGED_CLIENT_STATUSES:
        return None  # 401, 404, 429: no thread, no row
    return await asyncio.to_thread(record, scope, exc, status, **kw)


def debug_for(scope: dict, row: ErrorLog | None, exc: BaseException | None = None) -> dict | None:
    """What the answer carries for an administrator who made the request (not for one acting as someone else)."""
    actor = (scope.get("state") or {}).get("actor") or {}
    if row is None or actor.get("role") != "admin" or actor.get("imp"):
        return None
    return {"id": row.id, "type": row.error_type, "message": row.message, "route": row.route, "status": row.status,
            "stack": (row.stack or "")[-4000:] or None}
