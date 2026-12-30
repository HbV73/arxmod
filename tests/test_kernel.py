from contextlib import asynccontextmanager
from typing import Annotated
from unittest.mock import AsyncMock

import pytest
from fastapi import APIRouter, Depends
from fastapi.testclient import TestClient
from pydantic import BaseModel, ValidationError

from kernel.app import create_app
from kernel.config import Settings
from kernel.http.deps import get_store
from kernel.http.response import ApiResponse
from kernel.modules.registry import Module, ordered
from kernel.persistence.document import Mongo, RedisStore
from kernel.persistence.factory import PortableStore, connect
from kernel.persistence.ports import Store
from kernel.persistence.sql import SQL
from kernel.security import Principal, require_permission


@pytest.fixture(autouse=True)
def isolate(monkeypatch):
    for name in (
        "database_url",
        "environment",
        "cors_origins",
        "otel_exporter_otlp_endpoint",
        "db_timeout",
        "db_pool_size",
        "log_level",
    ):
        monkeypatch.delenv(name.upper(), raising=False)
        monkeypatch.delenv(name, raising=False)


def cfg(**kwargs):
    return Settings(_env_file=None, **kwargs)


def test_defaults():
    assert cfg().backend == "postgresql"
    assert not cfg().cors_origins


@pytest.mark.parametrize(
    "url,adapter",
    [
        ("postgresql://localhost/db", SQL),
        ("mysql://localhost/db", SQL),
        ("mongodb://localhost/db", Mongo),
        ("redis://localhost/0", RedisStore),
    ],
)
async def test_switch(url, adapter, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", url)
    db = connect(cfg())
    try:
        assert isinstance(db, adapter)
    finally:
        await db.close()


@pytest.mark.parametrize(
    "options",
    [
        dict(environment="production"),
        dict(database_url="sqlite:///tmp"),
        dict(database_url="mongodb://localhost"),
        dict(cors_origins=["*"]),
        dict(db_pool_size=0),
    ],
)
def test_bad_settings(options):
    with pytest.raises(ValidationError):
        cfg(**options)


def test_no_secret_in_repr():
    assert "secret" not in repr(cfg(database_url="postgresql://u:secret@localhost/db"))


def test_order():
    assert [s.name for s in ordered([Module("a", dependencies=("b",)), Module("b")])] == ["b", "a"]


@pytest.mark.parametrize(
    "mods",
    [
        [Module("a"), Module("a")],
        [Module("a", dependencies=("b",))],
        [Module("a", dependencies=("a",))],
    ],
)
def test_bad_graph(mods):
    with pytest.raises(ValueError):
        ordered(mods)


def test_health():
    db = AsyncMock()
    with TestClient(create_app(cfg(), extensions=[], factory=lambda _: db)) as c:
        assert c.get("/live").is_success
        db.ping.assert_not_awaited()
        r = c.get("/ready", headers={"X-Request-Id": "abc", "Origin": "https://unknown.example"})
        assert r.headers["x-request-id"] == "abc"
        assert r.headers["x-api-version"] == "v1"
        assert "access-control-allow-origin" not in r.headers
        assert r.json()["data"]["db"] == "ok"
        db.ping.side_effect = ConnectionError("sensitive")
        r = c.get("/health")
        assert r.status_code == 503 and "sensitive" not in r.text
        assert c.get("/live").is_success
        assert "GET" in c.post("/ready").headers["allow"]
    db.close.assert_awaited_once()


def test_lifecycle():
    events = []
    db = AsyncMock()

    @asynccontextmanager
    async def first(app):
        events.append("start")
        try:
            yield
        finally:
            events.append("stop")

    @asynccontextmanager
    async def second(app):
        raise RuntimeError("startup")
        yield

    mods = [Module("a", lifespan=first), Module("b", lifespan=second, dependencies=("a",))]
    with pytest.raises(RuntimeError, match="startup"):
        with TestClient(create_app(cfg(), extensions=mods, factory=lambda _: db)):
            pass
    assert events == ["start", "stop"]
    db.close.assert_awaited_once()


class Input(BaseModel):
    value: int


def test_public_contract():
    router = APIRouter()

    @router.post("/test")
    async def route(body: Input, store: Annotated[Store, Depends(get_store)]) -> ApiResponse[int]:
        await store.put("count", str(body.value))
        return ApiResponse[int](data=body.value)

    db = AsyncMock()
    app = create_app(cfg(), extensions=[Module("a", router, public=True)], factory=lambda _: db)
    with TestClient(app) as c:
        r = c.post("/api/v1/test", json={"value": "secret-input"})
        assert r.status_code == 422 and "secret-input" not in r.text
        assert c.post("/api/v1/test", json={"value": 2}).json()["data"] == 2
        db.put.assert_awaited_once_with("count", "2")
        assert c.get("/openapi.json").is_success


def test_fail_closed():
    router = APIRouter()

    @router.get("/test", dependencies=[Depends(require_permission("test.read"))])
    async def route():
        return True

    app = create_app(cfg(), extensions=[Module("a", router)], factory=lambda _: AsyncMock())
    with TestClient(app) as c:
        r = c.get("/api/v1/test")
        assert r.status_code == 401 and r.headers["www-authenticate"] == "Bearer"
        app.state.authenticate = AsyncMock(return_value=Principal("1", frozenset({"auth.admin"})))
        assert c.get("/api/v1/test").status_code == 403
        app.state.authenticate = AsyncMock(return_value=Principal("1", frozenset({"test.read"})))
        assert c.get("/api/v1/test").status_code == 200
        app.state.authenticate.assert_awaited_once()


def test_collision():
    router = APIRouter()

    @router.get("/items/{id}")
    async def route(id: str):
        return id

    with pytest.raises(ValueError, match="Duplicate route"):
        create_app(cfg(), extensions=[Module("a", router), Module("b", router)])


@pytest.mark.parametrize(
    "key,value", [("", "a"), ("a" * 161, "b"), ("a", "\0"), ("a", "س" * 30001)]
)
async def test_invalid_record(key, value):
    with pytest.raises(ValueError):
        await PortableStore(AsyncMock()).put(key, value)


def test_no_automatic_sql_on_nosql(monkeypatch):
    from unittest.mock import Mock

    from kernel import migrate

    monkeypatch.setenv("DATABASE_URL", "mongodb://localhost/test")
    upgrade = Mock()
    monkeypatch.setattr(migrate.command, "upgrade", upgrade)
    migrate.main()
    upgrade.assert_not_called()


def test_generic_500():
    router = APIRouter()

    @router.get("/broken")
    async def broken():
        raise ValueError("private")

    app = create_app(
        cfg(), extensions=[Module("a", router, public=True)], factory=lambda _: AsyncMock()
    )
    with TestClient(app, raise_server_exceptions=False) as c:
        r = c.get("/api/v1/broken", headers={"X-Request-Id": "trace-1"})
        assert r.status_code == 500 and "private" not in r.text
        assert r.headers["X-Request-Id"] == "trace-1"


def test_mysql_rejects_malformed_pin():
    with pytest.raises(ValueError):
        SQL(cfg(database_url="mysql://localhost/db", mysql_server_public_key="invalid"))
