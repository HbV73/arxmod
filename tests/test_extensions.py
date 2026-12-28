import asyncio
import hashlib
from unittest.mock import AsyncMock

import pytest
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.testclient import TestClient

from kernel.app import create_app
from kernel.config import Settings
from kernel.extensions.access import current_tenant, tenant
from kernel.extensions.events import EventBus
from kernel.extensions.jobs import Jobs
from kernel.modules.registry import Module
from kernel.security import require_permission


def configuration():
    return Settings(
        _env_file=None,
        features=["auth", "rbac", "tenancy"],
        role_permissions={"editor": ["write"], "reader": []},
        auth_tokens={
            hashlib.sha256((c * 40).encode()).hexdigest(): dict(
                subject=c, tenant=org, roles=[role], expires_at=expiry
            )
            for c, org, role, expiry in [
                ("a", "one", "editor", 4102444800),
                ("b", "two", "editor", 4102444800),
                ("c", "one", "reader", 4102444800),
                ("d", "two", "editor", 1),
            ]
        },
    )


@pytest.mark.parametrize("features", [["auth"], ["rbac"], ["tenancy"], ["scheduler"], ["unknown"]])
def test_bad_flags(features):
    with pytest.raises(ValueError):
        Settings(_env_file=None, features=features, auth_tokens={})


@pytest.mark.parametrize("mode", ["sql", "redis", "mongo", None])
def test_native_rejected(mode):
    with pytest.raises(ValueError, match="storage"):
        create_app(configuration(), extensions=[Module("native", storage=mode)])


def test_tenant_routes():
    router = APIRouter()
    db = AsyncMock()
    values = {}
    db.put.side_effect = values.__setitem__
    db.get.side_effect = values.get

    @router.put("/item", dependencies=[Depends(require_permission("write"))])
    async def put(request: Request, value: str):
        await request.app.state.store.put("item", value)

    @router.get("/item")
    async def get(request: Request):
        return await request.app.state.store.get("item")

    app = create_app(
        configuration(),
        extensions=[Module("demo", router, public=True, storage="store")],
        factory=lambda _: db,
    )
    path = "/api/v1/item"

    def headers(c):
        return {"Authorization": "Bearer " + c * 40, "X-Tenant": "two"}

    with TestClient(app) as client:
        assert client.get(path).status_code == 401
        for c in ("d", "x"):
            assert client.get(path, headers=headers(c)).status_code == 401
        assert client.put(path + "?value=no", headers=headers("c")).status_code == 403
        assert client.put(path + "?value=yes", headers=headers("a")).status_code == 200
        assert client.get(path, headers=headers("b")).json() is None
        assert client.get(path, headers=headers("c")).json() == "yes"
        assert client.put(path + "?value=two", headers=headers("b")).status_code == 200
        assert client.get(path, headers=headers("a")).json() == "yes"
        assert len(values) == 2
    assert tenant.get() is None


async def test_events():
    bus = EventBus()
    calls = []

    async def listener(data):
        calls.append(data["value"])

    bus.subscribe("created", listener)
    with pytest.raises(ValueError):
        bus.subscribe("created", listener)
    await bus.publish("other", {})
    await bus.publish("created", {"value": 5})
    assert calls == [5]


async def test_queue(tmp_path):
    path = str(tmp_path / "work")
    calls = []

    async def task(data):
        calls.append((current_tenant(), data["id"]))

    api = Jobs(path, True)
    api.register("task", task)
    with pytest.raises(HTTPException):
        await api.enqueue("task", {})
    token = tenant.set("acme")
    try:
        await api.enqueue("task", {"id": 1})
    finally:
        tenant.reset(token)
    workers = [Jobs(path, True) for _ in range(2)]
    for worker in workers:
        worker.register("task", task)
    assert sum(await asyncio.gather(*(w.run_one() for w in workers))) == 1
    assert calls == [("acme", 1)]
    assert tenant.get() is None


async def test_retry(tmp_path):
    queue = Jobs(str(tmp_path / "work"))
    failing = AsyncMock(side_effect=RuntimeError)
    queue.register("bad", failing)
    await queue.enqueue("bad", {})
    for i in range(3):
        assert await queue.run_one()
        assert not await queue.run_one()
        queue._execute("UPDATE jobs SET due=0")
    assert not await queue.run_one()
    assert queue._execute("SELECT failed,attempts FROM jobs") == (1, 3)


async def test_schedule_and_recovery(tmp_path):
    path = str(tmp_path / "work")
    task = AsyncMock()
    for _ in range(2):
        queue = Jobs(path, scheduler=True)
        queue.register("task", task)
        queue.every("daily", "task", 86400, {})
        await queue.run_one()
    task.assert_awaited_once()
    await queue.enqueue("task", {})
    assert queue._claim(__import__("time").time(), "lost")
    assert not await queue.run_one()
    queue._execute("UPDATE jobs SET due=0")
    assert await queue.run_one()
    assert task.await_count == 2


def test_opt_in_plugins(monkeypatch):
    from types import SimpleNamespace

    from kernel.extensions import plugins

    spec = Module("analytics", dependencies=("base",))
    entry = SimpleNamespace(name="analytics", load=lambda: spec)
    monkeypatch.setattr(plugins, "entry_points", lambda **kwargs: [entry])
    assert plugins.installed([]) == []
    with pytest.raises(ValueError, match="Missing"):
        plugins.installed(["unknown"])
    settings = Settings(_env_file=None, enabled_extensions=["analytics"])
    with pytest.raises(ValueError, match="Missing module"):
        create_app(settings, extensions=[])
    create_app(settings, extensions=[Module("base")])
    monkeypatch.setattr(plugins, "entry_points", lambda **kwargs: [entry, entry])
    with pytest.raises(ValueError, match="ambiguous"):
        plugins.installed(["analytics"])
