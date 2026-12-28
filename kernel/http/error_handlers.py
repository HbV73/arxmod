import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from .response import ApiResponse


def register_exception_handlers(app: FastAPI) -> None:
    def error(code, message, data=None, headers=None):
        return JSONResponse(
            ApiResponse[object](status=False, message=message, data=data, code=code).model_dump(
                mode="json"
            ),
            status_code=code,
            headers=headers,
        )

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError):
        return error(
            422,
            "Request validation failed",
            [{"field": e["loc"], "type": e["type"]} for e in exc.errors()],
        )

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        return error(
            exc.status_code,
            exc.detail if isinstance(exc.detail, str) else "Request failed",
            headers=exc.headers,
        )

    @app.exception_handler(Exception)
    async def unexpected(request: Request, exc: Exception):
        rid = getattr(request.state, "request_id", "unknown")
        structlog.get_logger().error("unhandled_exception", request_id=rid, kind=type(exc).__name__)
        return error(
            500, "Internal server error", headers={"X-Request-Id": rid, "X-API-Version": "v1"}
        )
