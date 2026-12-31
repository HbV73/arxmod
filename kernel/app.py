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
from kernel.extensions.access import TenantStore, tenant, token_provider
from kernel.extensions.accounts import routes
from kernel.extensions.events import EventBus
from kernel.extensions.plugins import installed
from kernel.extensions.services import ServiceMiddleware, install
from kernel.http.error_handlers import register_exception_handlers
from kernel.http.middleware import APIVersionMiddleware, RequestIdMiddleware
from kernel.http.response import ApiResponse
from kernel.modules.registry import Module, discover, ordered
from kernel.observability import configure_structlog, setup_telemetry
from kernel.persistence.factory import PortableStore, connect
from kernel.persistence.ports import Backend
from kernel.security import Principal, require_principal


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

    specs = ordered([*specs, *installed(s.enabled_extensions)])
    scoped = "tenancy" in s.features
    if scoped and any(mod.storage not in {"store", "none"} for mod in specs):
        raise ValueError("Tenancy requires explicit store or none storage")

    async def bind_tenant(user: Principal = Depends(require_principal)):
        from fastapi import HTTPException

        if not user.tenant:
            raise HTTPException(403, "Tenant required")
        token = tenant.set(user.tenant)
        try:
            yield
        finally:
            tenant.reset(token)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        async with AsyncExitStack() as stack:
            db = factory(s)
            stack.push_async_callback(db.close)
            app.state.store = TenantStore(db) if scoped else PortableStore(db)
            app.state.backend = app.state.store if scoped else db
            app.state.ping = db.ping
            provider = token_provider(s) if "auth" in s.features else None
            provider = install(app, s, provider)
            app.state.authenticate = provider
            if "events" in s.features:
                app.state.events = EventBus()
            if "jobs" in s.features:
                from kernel.extensions.jobs import Jobs

                app.state.jobs = Jobs(s.queue_path, scoped, "scheduler" in s.features)
            for mod in specs:
                if mod.lifespan:
                    await stack.enter_async_context(mod.lifespan(app))
            if provider and app.state.authenticate is not provider:
                raise RuntimeError("Conflicting authentication providers")
            yield

    app = FastAPI(title=s.app_name, version=s.app_version, lifespan=lifespan)
    register_exception_handlers(app)
    if "accounts" in s.features:
        app.include_router(routes(s))
    if s.features.intersection({"audit", "rate_limit", "accounts"}):
        app.add_middleware(ServiceMiddleware, settings=s)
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
                await app.state.ping()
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
            if "accounts" in s.features and route.path.split("/")[1] in {"auth"}:
                raise ValueError("Reserved accounts route")
            for method in route.methods or ():
                key = (method, re.sub(r"{[^}]+}", "{}", route.path))
                if key in seen:
                    raise ValueError(f"Duplicate route {key}")
                seen.add(key)
        app.include_router(
            mod.router,
            prefix="/api/v1",
            dependencies=[Depends(bind_tenant)]
            if scoped
            else ([] if mod.public else [Depends(require_principal)]),
        )
    setup_telemetry(app)
    return app
