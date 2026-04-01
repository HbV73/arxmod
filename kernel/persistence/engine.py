from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from kernel.config import Settings


def create_engine_from_settings(settings: Settings) -> AsyncEngine:
    return create_async_engine(
        settings.database_url,
        pool_pre_ping=True,
        pool_recycle=3600,
        echo=False,
    )


def create_sync_engine_from_settings(settings: Settings) -> Engine:
    return create_engine(
        settings.database_url.replace("mysql+asyncmy://", "mysql+pymysql://", 1),
        pool_pre_ping=True,
        pool_recycle=3600,
        echo=False,
    )
