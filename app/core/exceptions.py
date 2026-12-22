"""Uygulama hataları ve standart JSON hata formatı.

Tüm hatalar şu biçimde döner:

    {
      "success": false,
      "status": 404,
      "error": {"code": "NOT_FOUND", "message": "Talep bulunamadı", "details": null},
      "path": "/api/v1/requests/99",
      "request_id": "3f2c..."   # aynı değer X-Request-ID başlığında ve loglarda
    }
"""

from __future__ import annotations

import logging
from http import HTTPStatus
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import request_id_var

logger = logging.getLogger(__name__)


class AppError(Exception):
    """Tüm iş/uygulama hatalarının temel sınıfı."""

    status_code: int = 400
    code: str = "BAD_REQUEST"

    def __init__(self, message: str, details: Any | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details
        self.headers: dict[str, str] = {}


class BusinessRuleError(AppError):
    status_code = 400
    code = "BUSINESS_RULE_VIOLATION"


class UnauthorizedError(AppError):
    status_code = 401
    code = "UNAUTHORIZED"


class ForbiddenError(AppError):
    status_code = 403
    code = "FORBIDDEN"


class NotFoundError(AppError):
    status_code = 404
    code = "NOT_FOUND"


class ConflictError(AppError):
    status_code = 409
    code = "CONFLICT"


_DEFAULT_CODES: dict[int, str] = {
    400: "BAD_REQUEST",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    422: "VALIDATION_ERROR",
    429: "RATE_LIMITED",
    500: "INTERNAL_ERROR",
}

_DEFAULT_MESSAGES: dict[int, str] = {
    401: "Kimlik doğrulama gerekli.",
    403: "Bu işlem için yetkiniz yok.",
    404: "İstenen kaynak bulunamadı.",
    405: "Bu HTTP metodu desteklenmiyor.",
}


def error_body(status_code: int, code: str, message: str, details: Any, path: str) -> dict[str, Any]:
    return {
        "success": False,
        "status": status_code,
        "error": {"code": code, "message": message, "details": details},
        "path": path,
        "request_id": request_id_var.get(),
    }


async def _app_error_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, AppError)
    headers = dict(exc.headers)
    if exc.status_code == 401:
        headers["WWW-Authenticate"] = "Bearer"
    return JSONResponse(
        status_code=exc.status_code,
        content=error_body(exc.status_code, exc.code, exc.message, exc.details, request.url.path),
        headers=headers,
    )


async def _http_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)
    status_code = exc.status_code
    detail = exc.detail
    try:
        default_phrase = HTTPStatus(status_code).phrase
    except ValueError:
        default_phrase = ""
    if not isinstance(detail, str) or detail == default_phrase:
        message = _DEFAULT_MESSAGES.get(status_code, default_phrase or "Hata")
    else:
        message = detail
    return JSONResponse(
        status_code=status_code,
        content=error_body(
            status_code, _DEFAULT_CODES.get(status_code, "HTTP_ERROR"), message, None, request.url.path
        ),
        headers=getattr(exc, "headers", None),
    )


async def _validation_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    details = [
        {
            "field": ".".join(str(part) for part in err.get("loc", ()) if part != "body"),
            "message": err.get("msg", ""),
            "type": err.get("type", ""),
        }
        for err in exc.errors()
    ]
    return JSONResponse(
        status_code=422,
        content=error_body(422, "VALIDATION_ERROR", "Gönderilen veriler doğrulanamadı.", details, request.url.path),
    )


async def _unhandled_handler(request: Request, exc: Exception) -> JSONResponse:
    # Ayrıntı sadece sunucu loguna yazılır; istemciye iç bilgi sızdırılmaz.
    logger.exception("Beklenmeyen hata: %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content=error_body(500, "INTERNAL_ERROR", "Beklenmeyen bir sunucu hatası oluştu.", None, request.url.path),
    )


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, _app_error_handler)
    app.add_exception_handler(StarletteHTTPException, _http_exception_handler)
    app.add_exception_handler(RequestValidationError, _validation_handler)
    app.add_exception_handler(Exception, _unhandled_handler)
