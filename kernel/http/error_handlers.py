from __future__ import annotations

from typing import Any

import structlog
from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


def _error_body(
    *,
    code: int,
    message: str,
    data: Any = None,
) -> dict[str, Any]:
    return {
        "status": False,
        "message": message,
        "data": data,
        "code": code,
    }


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        http_code = status.HTTP_422_UNPROCESSABLE_ENTITY
        body = _error_body(
            code=http_code,
            message="Request validation failed",
            data=exc.errors(),
        )
        return JSONResponse(status_code=http_code, content=body)

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        msg, details = _normalize_http_detail(exc.detail)
        body = _error_body(code=exc.status_code, message=msg, data=details)
        return JSONResponse(status_code=exc.status_code, content=body)

    @app.exception_handler(Exception)
    async def unhandled_handler(request: Request, exc: Exception) -> JSONResponse:
        structlog.get_logger(__name__).error(
            "unhandled_exception",
            exc_info=(type(exc), exc, exc.__traceback__),
        )
        http_code = status.HTTP_500_INTERNAL_SERVER_ERROR
        body = _error_body(
            code=http_code,
            message="An unexpected error occurred",
            data=None,
        )
        return JSONResponse(status_code=http_code, content=body)


def _normalize_http_detail(detail: Any) -> tuple[str, Any]:
    if detail is None:
        return "Error", None
    if isinstance(detail, str):
        return detail, None
    if isinstance(detail, list):
        return "Request error", detail
    if isinstance(detail, dict):
        return str(detail.get("message") or detail.get("msg") or "Error"), detail
    return str(detail), detail
