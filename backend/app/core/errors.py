from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DataError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core import errorlog, lang, messages

EXPECTED = {"feature_off", "maintenance", "password_needed"}
SERVER_ERROR_TEXT = "Что-то сломалось у нас. Попробуйте ещё раз."


class ApiError(Exception):
    def __init__(self, status: int, detail: str, title: str | None = None, headers: dict[str, str] | None = None,
                 code: str | None = None):
        self.status, self.detail, self.title, self.headers, self.code = status, detail, title or detail, headers, code


# what a person calls the fields they fill in; a field that is not here is not named
FIELD_NAMES = {
    "email": ("Email", "Email", "Email"),
    "password": ("Пароль", "Құпиясөз", "Password"),
    "name": ("Имя", "Аты", "Name"),
    "city": ("Город", "Қала", "City"),
    "amount": ("Сумма", "Сома", "Amount"),
    "target": ("Сумма цели", "Мақсат сомасы", "Goal amount"),
    "balance": ("Остаток", "Қалдық", "Balance"),
    "date": ("Дата", "Күні", "Date"),
    "dueOn": ("Дата", "Күні", "Date"),
    "dayOfMonth": ("День месяца", "Айдың күні", "Day of the month"),
    "interestRate": ("Ставка", "Мөлшерлеме", "Rate"),
    "note": ("Заметка", "Ескертпе", "Note"),
    "text": ("Текст", "Мәтін", "Text"),
}


def _field_text(where: str) -> str:
    """The answer to a request that did not pass the schema: the library speaks English about its own types, so a
    person gets the name of the field instead."""
    if (names := FIELD_NAMES.get(where.rsplit(".", 1)[-1])) is None:
        return lang.pick("Проверьте, что введено: одно из значений не подходит.", "Енгізілгенді тексеріңіз: мәндердің бірі сәйкес емес.",
                         "Check what you entered: one of the values does not fit.")
    return lang.pick(f"Проверьте поле «{names[0]}».", f"«{names[1]}» өрісін тексеріңіз.", f"Check the “{names[2]}” field.")


def problem(status: int, title: str, detail: str, code: str | None = None, extra: dict | None = None) -> JSONResponse:
    """RFC 7807 problem details. The frontend reads `detail` and falls back to `title`; `code`, when set, lets it
    tell a case it can handle by itself (``csrf``: the tab holds the token of a replaced session). `extra`: `requestId`
    (what a person reads out to support) and, for an administrator only, `debug` (the type, the message, the traceback)."""
    title, detail = messages.tr(title), messages.tr(detail)  # in the language of the request (core/lang.py)
    content = {"type": "about:blank", "title": title, "status": status, "detail": detail}
    if code:
        content["code"] = code
    content.update(extra or {})
    return JSONResponse(
        status_code=status,
        content=content,
        media_type="application/problem+json",
    )


async def failure(scope: dict, exc: BaseException | None, status: int, title: str, detail: str,
                  code: str | None = None, **kw) -> JSONResponse:
    """The answer for an error that is written to the log: short for a person, with the code to quote; an
    administrator also gets the details. Refused requests of little interest (401, 404, 429) are not logged."""
    row = await errorlog.capture(scope, exc, status, **kw)
    rid = (scope.get("state") or {}).get("request_id")
    extra: dict = {}
    if status >= 500 and rid:  # a refusal keeps the plain problem body (the v1 contract); only a failure carries a code
        extra["requestId"] = rid
        detail = f"{messages.tr(detail)} {lang.pick('Код ошибки', 'Қате коды', 'Error code')}: {rid}."
    if (debug := errorlog.debug_for(scope, row, exc)) is not None:
        extra["debug"] = {**debug, "requestId": rid}
    return problem(status, title, detail, code, extra)


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api(request: Request, exc: ApiError):
        if exc.code in EXPECTED:  # a switch of the administrator at work, not a failure: no log row, no error code
            return problem(exc.status, exc.title, exc.detail, exc.code)
        r = await failure(request.scope, exc, exc.status, exc.title, exc.detail, exc.code)
        r.headers.update(exc.headers or {})
        return r

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException):
        return await failure(request.scope, exc, exc.status_code, str(exc.detail), str(exc.detail))

    @app.exception_handler(OverflowError)
    @app.exception_handler(DataError)
    async def _range(request: Request, exc: Exception):
        # 22001: a text longer than its column (PostgreSQL), not a number: say so instead of "number out of range"
        if getattr(getattr(exc, "orig", None), "sqlstate", None) == "22001":
            return await failure(request.scope, exc, 422, "Некорректные данные", "Текст длиннее допустимого")
        return await failure(request.scope, exc, 422, "Некорректные данные", "Число вне допустимых границ")

    @app.exception_handler(Exception)
    async def _unexpected(request: Request, exc: Exception):
        return await failure(request.scope, exc, 500, "Что-то сломалось у нас", SERVER_ERROR_TEXT)

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError):
        first = exc.errors()[0] if exc.errors() else {}
        where = ".".join(str(p) for p in first.get("loc", []) if p != "body")
        text = _field_text(where)
        # the message of the validator may quote what was typed: the log keeps the place, not the value
        return await failure(request.scope, exc, 422, "Некорректные данные", text, message=f"поле {where or '?'}: {first.get('type', 'invalid')}",
                             stack="")
