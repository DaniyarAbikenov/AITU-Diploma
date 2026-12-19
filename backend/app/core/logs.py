"""One logging setup for the whole process. Without it the root logger stays at WARNING and every `log.info` of the
application is lost.

Format: JSON lines in production (one object per line, easy to read with `docker compose logs backend | jq`), plain text
elsewhere. LOG_LEVEL (default INFO) and LOG_FORMAT (json | text) override the defaults.

What may be written: numeric ids, codes, route templates, statuses, durations. Never request bodies, query strings,
amounts, descriptions, e-mail addresses, IP addresses, tokens. Every message and every extra value passes through
`errorlog.scrub` as a second line of defence."""
import json
import logging
import os
import sys
from contextvars import ContextVar

request_id: ContextVar[str | None] = ContextVar("log_request_id", default=None)
user_id: ContextVar[int | None] = ContextVar("log_user_id", default=None)

ACCESS = logging.getLogger("app.access")
EVENTS = logging.getLogger("app.events")
# attributes a caller may attach with `extra=`; anything else is ignored
FIELDS = ("route", "method", "status", "ms", "db_ms", "queries", "action", "actor_role", "subject_id", "job", "ok",
          "duration_ms", "bank", "count", "skipped", "duplicates", "review", "reason", "cache")
_BASE = set(vars(logging.makeLogRecord({}))) | {"message", "asctime"}


def _scrub(text: str) -> str:
    from app.core.errorlog import scrub  # imported late: errorlog needs the database
    return scrub(text, 2000) or ""


class _Context(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if getattr(record, "request_id", None) is None:
            record.request_id = request_id.get()
        if getattr(record, "user_id", None) is None:
            record.user_id = user_id.get()
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        out = {"ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S") + f".{int(record.msecs):03d}Z", "level": record.levelname,
               "logger": record.name, "msg": _scrub(record.getMessage())}
        for k in ("request_id", "user_id", *FIELDS):
            v = getattr(record, k, None)
            if v is not None:
                out[k] = _scrub(v) if isinstance(v, str) else v
        if record.exc_info:
            out["exc"] = _scrub(self.formatException(record.exc_info))
        return json.dumps(out, ensure_ascii=False, default=str)


class TextFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        rid = getattr(record, "request_id", None)
        line = f"{self.formatTime(record, '%H:%M:%S')} {record.levelname:<7} {record.name}: {_scrub(record.getMessage())}"
        line += f" [{rid}]" if rid else ""
        return line + ("\n" + self.formatException(record.exc_info) if record.exc_info else "")


def configure(production: bool) -> None:
    level = os.getenv("LOG_LEVEL", "INFO").upper()
    fmt = os.getenv("LOG_FORMAT", "json" if production else "text").lower()
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter() if fmt == "json" else TextFormatter())
    handler.addFilter(_Context())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level if level in logging.getLevelNamesMapping() else "INFO")
    for name in ("uvicorn", "uvicorn.error"):  # one format for the server's own lines too
        lg = logging.getLogger(name)
        lg.handlers[:] = []
        lg.propagate = True
    logging.getLogger("uvicorn.access").disabled = True  # replaced by app.access
    for noisy in ("sqlalchemy.engine", "httpx", "httpcore", "urllib3", "asyncio"):  # httpx prints full request URLs
        logging.getLogger(noisy).setLevel(logging.WARNING)
    ACCESS.disabled = os.getenv("ACCESS_LOG", "1") != "1"


def event(name: str, **fields) -> None:
    """A fact worth one line: sign-in, a failed attempt, a finished job. `fields` only from FIELDS."""
    EVENTS.info(name, extra={"action": name, **{k: v for k, v in fields.items() if k in FIELDS}})
