from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DataError
from starlette.exceptions import HTTPException as StarletteHTTPException


class ApiError(Exception):
    def __init__(self, status: int, detail: str, title: str | None = None, headers: dict[str, str] | None = None,
                 code: str | None = None):
        self.status, self.detail, self.title, self.headers, self.code = status, detail, title or detail, headers, code


def problem(status: int, title: str, detail: str, code: str | None = None) -> JSONResponse:
    """RFC 7807 problem details. The frontend reads `detail` and falls back to `title`; `code`, when set, lets it
    tell a case it can handle by itself (``csrf``: the tab holds the token of a replaced session)."""
    content = {"type": "about:blank", "title": title, "status": status, "detail": detail}
    if code:
        content["code"] = code
    return JSONResponse(
        status_code=status,
        content=content,
        media_type="application/problem+json",
    )


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api(_: Request, exc: ApiError):
        r = problem(exc.status, exc.title, exc.detail, exc.code)
        r.headers.update(exc.headers or {})
        return r

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException):
        return problem(exc.status_code, str(exc.detail), str(exc.detail))

    @app.exception_handler(OverflowError)
    @app.exception_handler(DataError)
    async def _range(_: Request, exc: Exception):
        # 22001: a text longer than its column (PostgreSQL), not a number: say so instead of "number out of range"
        if getattr(getattr(exc, "orig", None), "sqlstate", None) == "22001":
            return problem(422, "Некорректные данные", "Текст длиннее допустимого")
        return problem(422, "Некорректные данные", "Число вне допустимых границ")

    @app.exception_handler(Exception)
    async def _unexpected(_: Request, exc: Exception):
        return problem(500, "Внутренняя ошибка", "Что-то пошло не так. Попробуйте ещё раз.")

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError):
        first = exc.errors()[0] if exc.errors() else {}
        where = ".".join(str(p) for p in first.get("loc", []) if p != "body")
        return problem(422, "Некорректные данные", f"{where}: {first.get('msg', 'invalid')}".strip(": "))
