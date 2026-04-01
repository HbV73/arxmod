from __future__ import annotations

from typing import Optional

from sqlalchemy.engine import Engine
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import Session, sessionmaker

_session_factory: Optional[async_sessionmaker[AsyncSession]] = None
_sync_session_factory: Optional[sessionmaker[Session]] = None


def get_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    global _session_factory
    _session_factory = async_sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    return _session_factory


def get_sync_session_factory(engine: Engine) -> sessionmaker[Session]:
    global _sync_session_factory
    _sync_session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    return _sync_session_factory
