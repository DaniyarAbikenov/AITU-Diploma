"""Request size limit, protective headers and a request id. Plain ASGI: nothing is buffered."""
import logging
import uuid

from starlette.datastructures import MutableHeaders

from app.core import lang, logs
from app.core.config import settings
from app.core.errors import SERVER_ERROR_TEXT, failure, problem
from app.core.monitoring import route_of

log = logging.getLogger("app.guard")
MAX_BODY = 256 * 1024
MAX_UPLOAD_BODY = 11 * 1024 * 1024
MAX_TRANSFER_BODY = 40 * 1024 * 1024  # a whole export of the person (POST /me/import)
UPLOADS = ("/api/v1/imports", "/api/v1/imports/preview", "/api/v1/admin/scenarios/validate", "/api/v1/admin/scenarios/import")
TRANSFERS = ("/api/v1/me/import", "/api/v1/me/import/preview")
HEADERS = {
    "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store", "Cross-Origin-Resource-Policy": "cross-origin",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
}


class _TooLarge(Exception):
    pass


class GuardMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        path = scope["path"]
        rid, started = uuid.uuid4().hex[:16], False
        scope.setdefault("state", {})["request_id"] = rid
        logs.request_id.set(rid)
        lang.use(lang.of_scope(scope))  # X-Language, then Accept-Language: texts of this answer (core/lang.py)

        async def send_guarded(message):
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                h = MutableHeaders(scope=message)
                h["X-Request-Id"] = rid
                docs = settings.enable_docs and path in ("/docs", "/redoc")
                for k, v in HEADERS.items():
                    if not (docs and k == "Content-Security-Policy"):
                        h.setdefault(k, v)
                for cookie in scope["state"].get("set_cookies") or ():  # core/security.queue_cookie
                    h.append("Set-Cookie", cookie)
                if settings.production:
                    h["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
            await send(message)

        limit = MAX_TRANSFER_BODY if path in TRANSFERS else MAX_UPLOAD_BODY if path in UPLOADS else MAX_BODY
        length = dict(scope["headers"]).get(b"content-length", b"0")
        seen = 0

        async def receive_limited():
            nonlocal seen
            message = await receive()
            if message["type"] == "http.request":
                seen += len(message.get("body", b""))
                if seen > limit:
                    raise _TooLarge
            return message

        async def too_large():
            what = f"Файл больше {limit // (1024 * 1024) - 1} МБ" if path in UPLOADS or path in TRANSFERS else "Запрос больше допустимого размера"
            await problem(413, "Слишком большой запрос", what)(scope, receive, send_guarded)

        if not length.isdigit() or int(length) > limit:
            return await too_large()
        try:
            await self.app(scope, receive_limited, send_guarded)
        except _TooLarge:
            if not started:
                await too_large()
        except Exception as exc:
            # Starlette's own 500 answer is built outside CORSMiddleware, so it has no CORS headers and the browser
            # shows only "Failed to fetch". Answer here instead: it passes through CORS like any other reply.
            if started:
                raise
            actor = scope["state"].get("actor") or {}
            log.exception("unhandled error in %s %s [%s]", scope.get("method"), path, rid,
                          extra={"route": route_of(scope), "method": scope.get("method"), "request_id": rid,
                                 "user_id": actor.get("id")})
            response = await failure(scope, exc, 500, "Что-то сломалось у нас", SERVER_ERROR_TEXT)
            await response(scope, receive, send_guarded)
