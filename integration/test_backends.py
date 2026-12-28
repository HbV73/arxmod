import asyncio
import os
from urllib.parse import urlsplit
from uuid import uuid4

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import insert

from alembic import command
from kernel.app import create_app
from kernel.config import Settings
from kernel.persistence.factory import PortableStore, connect
from kernel.persistence.sql import SQL, records


@pytest.fixture(scope="module")
def settings():
    url = os.environ["TEST_DATABASE_URL"]
    u = urlsplit(url)
    if (
        u.hostname not in {"localhost", "127.0.0.1"}
        or u.path != ("/15" if u.scheme == "redis" else "/arxmod_test")
        or u.query
        or u.fragment
    ):
        raise ValueError("Use a disposable local arxmod_test database or Redis 15")
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("DATABASE_URL", url)
        mp.setenv("ENVIRONMENT", "testing")
        s = Settings(_env_file=None)
        if s.backend in {"postgresql", "mysql"}:
            cfg = Config("alembic.ini")
            command.upgrade(cfg, "head")
            command.upgrade(cfg, "head")
            command.check(cfg)
        yield s


def test_readiness(settings):
    with TestClient(create_app(settings)) as c:
        assert c.get("/ready").status_code == 200


async def test_storage(settings):
    db = connect(settings)
    s = PortableStore(db)
    k = "Test:" + uuid4().hex
    try:
        assert await s.get(k) is None
        await s.put(k, "سلام 🌏")
        assert await s.get(k) == "سلام 🌏"
        assert await s.get(k.lower()) is None
        await s.put(k, "")
        assert await s.get(k) == ""
        await asyncio.gather(*(s.put(k, str(i)) for i in range(4)))
        assert await s.get(k) in {"0", "1", "2", "3"}
        assert await s.delete(k)
        assert not await s.delete(k)
        if isinstance(db, SQL):
            with pytest.raises(RuntimeError):
                async with db.transaction() as session:
                    await session.execute(insert(records).values(record_key=k, payload="rollback"))
                    raise RuntimeError
            assert await s.get(k) is None
    finally:
        try:
            await s.delete(k)
        finally:
            await db.close()


async def test_tenant_storage(settings):
    from kernel.extensions.access import TenantStore, tenant

    db = connect(settings)
    scoped = TenantStore(db)
    key = uuid4().hex

    async def check(org):
        scope = tenant.set(org)
        try:
            await scoped.put(key, org)
            await asyncio.sleep(0.01)
            assert await scoped.get(key) == org
            assert await scoped.delete(key)
        finally:
            tenant.reset(scope)

    try:
        await asyncio.gather(check("one"), check("two"))
    finally:
        await db.close()
