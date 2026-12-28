import asyncio
import re
from collections.abc import Callable, Sequence
from contextlib import AsyncExitStack, asynccontextmanager

import structlog
from fastapi import Depends, FastAPI, Response
from fastapi.routing import APIRoute
from pydantic import BaseModel
from starlette.middleware.cors import CORSMiddleware

from kernel.config import Settings
from kernel.http.error_handlers import register_exception_handlers
from kernel.http.middleware import APIVersionMiddleware, RequestIdMiddleware
from kernel.http.response import ApiResponse
from kernel.modules.registry import Module, discover, ordered
from kernel.observability import configure_structlog, setup_telemetry
from kernel.persistence.factory import PortableStore, connect
from kernel.persistence.ports import Backend
from kernel.security import require_principal


class Health(BaseModel):
    db: str


def create_app(
    settings: Settings | None = None,
    *,
    extensions: Sequence[Module] | None = None,
    factory: Callable[[Settings], Backend] = connect,
) -> FastAPI:
    s = settings or Settings()
    configure_structlog(s.log_level)
    specs = ordered(extensions) if extensions is not None else discover(s.enabled_modules)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        async with AsyncExitStack() as stack:
            db = factory(s)
            stack.push_async_callback(db.close)
            app.state.backend = db
            app.state.store = PortableStore(db)
            app.state.authenticate = None
            for mod in specs:
                if mod.lifespan:
                    await stack.enter_async_context(mod.lifespan(app))
            yield

    app = FastAPI(title="ArxMod", version="0.2.0", lifespan=lifespan)
    register_exception_handlers(app)
    if s.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=s.cors_origins,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
            allow_headers=["Authorization", "Content-Type", "X-Request-Id"],
            expose_headers=["X-Request-Id", "X-API-Version"],
        )
    app.add_middleware(APIVersionMiddleware, version=s.api_version_header)
    app.add_middleware(RequestIdMiddleware)

    @app.get("/live")
    async def live() -> ApiResponse[None]:
        return ApiResponse[None]()

    @app.get("/health", include_in_schema=False)
    @app.get("/ready", responses={503: {"model": ApiResponse[Health]}})
    async def ready(response: Response) -> ApiResponse[Health]:
        try:
            async with asyncio.timeout(s.db_timeout):
                await app.state.backend.ping()
        except Exception as exc:
            structlog.get_logger().warning("storage_unavailable", kind=type(exc).__name__)
            response.status_code = 503
            return ApiResponse[Health](
                status=False, message="Unavailable", code=503, data=Health(db="error")
            )
        return ApiResponse[Health](data=Health(db="ok"))

    seen = set()
    for mod in specs:
        if mod.router is None:
            continue
        for route in mod.router.routes:
            if not isinstance(route, APIRoute):
                raise ValueError("Use flat HTTP routers in module manifests")
            for method in route.methods or ():
                key = (method, re.sub(r"{[^}]+}", "{}", route.path))
                if key in seen:
                    raise ValueError(f"Duplicate route {key}")
                seen.add(key)
        app.include_router(
            mod.router,
            prefix="/api/v1",
            dependencies=[] if mod.public else [Depends(require_principal)],
        )
    setup_telemetry(app)
    return app
