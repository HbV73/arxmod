from __future__ import annotations

import datetime as dt
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI
from sqlalchemy import text
from starlette.middleware.cors import CORSMiddleware

from kernel.config import get_settings
from kernel.http.error_handlers import register_exception_handlers
from kernel.http.middleware import APIVersionMiddleware, RequestIdMiddleware
from kernel.http.router_registry import load_domain_routers, run_module_hooks
from kernel.http.response import api_ok
from kernel.observability import configure_structlog, setup_telemetry
from kernel.persistence.engine import create_engine_from_settings
from kernel.persistence.session import get_session_factory


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    settings = get_settings()
    engine = create_engine_from_settings(settings)
    app.state.engine = engine
    app.state.session_factory = get_session_factory(engine)
    run_module_hooks(app)
    setup_telemetry(app, engine)
    yield
    await engine.dispose()


def create_app() -> FastAPI:
    settings = get_settings()
    configure_structlog(settings.log_level)
    app = FastAPI(
        title="Arxmod API",
        version="0.1.0",
        lifespan=lifespan,
    )
    register_exception_handlers(app)
    app.add_middleware(RequestIdMiddleware)
    app.add_middleware(APIVersionMiddleware, version=settings.api_version_header)
    # Fully permissive CORS for dev/testing (any origin, any headers/methods).
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_origin_regex=".*",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["*"],
        max_age=86400,
    )
    for _name, router in load_domain_routers():
        app.include_router(router, prefix="/api/v1")

    @app.get("/health")
    async def health():
        return await health_payload(app)

    return app


async def health_payload(app: FastAPI) -> dict:
    db_status = "unknown"
    try:
        engine = app.state.engine
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        db_status = "ok"
    except Exception:
        db_status = "error"
    return api_ok(
        {
            "db": db_status,
            "time": dt.datetime.now(dt.timezone.utc).isoformat(),
        },
        message="ok",
    )
