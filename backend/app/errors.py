"""Jednolity format błędów API: `{"error": {"code": ..., "message": ...}}`."""

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger("app")

# Ścieżka do bazy jest informacją dla administratora (trafia do logu), a nie dla klienta API.
TIMETABLE_UNAVAILABLE_MESSAGE = "Rozkład jazdy jest chwilowo niedostępny na serwerze."


class ApiError(Exception):
    """Błąd domenowy, który ma trafić do klienta jako JSON."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def _body(code: str, message: str, details: Any = None) -> dict[str, Any]:
    error: dict[str, Any] = {"code": code, "message": message}
    if details is not None:
        error["details"] = details
    return {"error": error}


async def _api_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ApiError)
    return JSONResponse(_body(exc.code, exc.message), status_code=exc.status)


async def _http_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)
    message = exc.detail if isinstance(exc.detail, str) else "Błąd żądania"
    return JSONResponse(_body(f"http_{exc.status_code}", message), status_code=exc.status_code)


async def _validation_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    details = [
        {"field": ".".join(str(part) for part in error["loc"] if part != "body"), "message": error["msg"]}
        for error in exc.errors()
    ]
    return JSONResponse(_body("validation_error", "Nieprawidłowe dane wejściowe", details), status_code=422)


def timetable_unavailable(error: Exception) -> ApiError:
    """503 bez szczegółów technicznych; szczegóły (np. ścieżka bazy) idą do logu serwera."""
    logger.warning("Rozkład niedostępny: %s", error)
    return ApiError(503, "timetable_unavailable", TIMETABLE_UNAVAILABLE_MESSAGE)


class UnexpectedErrorMiddleware:
    """Nieobsłużony wyjątek zamienia na 500 w formacie `{"error": …}` i zapisuje w logu.

    Działa wewnątrz `CORSMiddleware` (rejestrowany przed nim), więc odpowiedź 500 ma nagłówki CORS
    i przeglądarka pokaże komunikat API zamiast „błędu sieci”.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = False

        async def tracking_send(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, receive, tracking_send)
        except Exception:
            logger.exception("Nieobsłużony błąd: %s %s", scope.get("method"), scope.get("path"))
            if started:  # pragma: no cover - odpowiedź już wysłana, nie da się jej podmienić
                raise
            body = _body("internal_error", "Wewnętrzny błąd serwera. Spróbuj ponownie za chwilę.")
            response = JSONResponse(body, status_code=500)
            await response(scope, receive, send)


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ApiError, _api_error)
    app.add_exception_handler(StarletteHTTPException, _http_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
