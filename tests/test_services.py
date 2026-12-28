import asyncio
from unittest.mock import AsyncMock

import pytest
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.testclient import TestClient

from kernel.app import create_app
from kernel.config import Settings
from kernel.extensions.access import tenant
from kernel.extensions.accounts import Accounts
from kernel.extensions.local import Audit, Cache, Files, Inbox, Local, throttle
from kernel.modules.registry import Module
from kernel.security import require_permission

BASE = "/api/v1/auth/"
CREDS = {"username": "tester", "password": "testing-password-123"}


def cfg(tmp_path, *flags, **options):
    return Settings(_env_file=None, services_path=str(tmp_path / "db"), features=flags, **options)


def client(settings):
    return TestClient(create_app(settings, extensions=[], factory=lambda _: AsyncMock()))


def header(pair):
    return {"Authorization": "Bearer " + pair["access_token"]}


def register(c):
    reg = c.post(BASE + "register", json=CREDS)
    assert reg.status_code == 201, reg.text
    return reg.json()["id"]


def login(c):
    res = c.post(BASE + "login", json=CREDS)
    assert res.status_code == 200, res.text
    assert res.headers["cache-control"] == "no-store"
    return res.json()


def test_off(tmp_path):
    with client(cfg(tmp_path)) as c:
        assert c.get(BASE + "me").status_code == 404
        assert not (tmp_path / "db").exists()


@pytest.mark.parametrize("flags", [(), ("accounts", "tenancy")])
def test_registration_limits(tmp_path, flags):
    with pytest.raises(ValueError):
        cfg(tmp_path, *flags, open_registration=True)


def test_sessions(tmp_path):
    s = cfg(tmp_path, "accounts", "audit", open_registration=True)
    with client(s) as c:
        assert c.post(BASE + "register", json={**CREDS, "roles": ["admin"]}).status_code == 422
        uid = register(c)
        assert c.post(BASE + "register", json=CREDS).status_code == 409
        assert (
            c.post(BASE + "login", json={**CREDS, "password": "wrong-password"}).status_code == 401
        )
        pair = login(c)
    with client(s) as c:
        assert c.get(BASE + "me", headers=header(pair)).json()["subject"] == uid
        data = {"refresh_token": pair["refresh_token"]}
        new = c.post(BASE + "refresh", json=data).json()
        assert c.post(BASE + "refresh", json=data).status_code == 401
        assert c.get(BASE + "me", headers=header(pair)).status_code == 401
        assert c.post(BASE + "logout", headers=header(new)).status_code == 200
        assert c.get(BASE + "me", headers=header(new)).status_code == 401
        assert (
            c.post(BASE + "refresh", json={"refresh_token": new["refresh_token"]}).status_code
            == 401
        )
        records = c.portal.call(c.app.state.audit.recent)
        assert any(row["actor"] == uid and "logout" in row["event"] for row in records)
        assert pair["access_token"] not in str(records)
        assert CREDS["password"].encode() not in (tmp_path / "db").read_bytes()


def test_password(tmp_path):
    with client(cfg(tmp_path, "accounts", open_registration=True)) as c:
        uid = register(c)
        pair, other = login(c), login(c)
        token = c.portal.call(c.app.state.accounts.reset_token, uid)
        body = {"password": CREDS["password"], "new_password": "changed-password"}
        assert c.post(BASE + "password", json=body, headers=header(pair)).status_code == 200
        for p in (pair, other):
            assert c.get(BASE + "me", headers=header(p)).status_code == 401
        reset = {"token": token, "new_password": "a-third-password"}
        assert c.post(BASE + "reset", json=reset).status_code == 401
        reset["token"] = c.portal.call(c.app.state.accounts.reset_token, uid)
        assert c.post(BASE + "reset", json=reset).status_code == 200
        assert c.post(BASE + "reset", json=reset).status_code == 401
        assert c.post(BASE + "login", json=CREDS).status_code == 401
        assert (
            c.post(BASE + "login", json={**CREDS, "password": reset["new_password"]}).status_code
            == 200
        )


async def test_atomic_refresh(tmp_path):
    db = Local(str(tmp_path / "db"), False)
    service = Accounts(db, cfg(tmp_path, "accounts"))
    await service.create(**CREDS)
    pair = await service.issue(account=(await db.query("SELECT * FROM accounts"))[0])
    results = await asyncio.gather(
        *(service.issue(refresh=pair["refresh_token"]) for _ in range(2)), return_exceptions=True
    )
    assert sum(isinstance(item, HTTPException) for item in results) == 1
    await db.query("UPDATE sessions SET expires=0")
    with pytest.raises(HTTPException):
        await service.issue(
            refresh=next(item for item in results if isinstance(item, dict))["refresh_token"]
        )


def test_limits(tmp_path):
    with client(cfg(tmp_path, "rate_limit", requests_per_minute=1)) as c:
        assert c.get("/bad").status_code == 404
        res = c.get("/other")
        assert res.status_code == 429 and int(res.headers["retry-after"]) > 0
        assert c.get("/live").status_code == 200


async def test_concurrent_limit(tmp_path):
    db = Local(str(tmp_path / "db"), False)
    counts = await asyncio.gather(*(throttle(db, "test", 3) for _ in range(8)))
    assert counts.count(0) == 3


async def test_scope(tmp_path):
    db = Local(str(tmp_path / "data"), True)
    cache, files, inbox, audit = Cache(db), Files(db, 3), Inbox(db), Audit(db)
    with pytest.raises(HTTPException):
        await cache.get("x")
    scope = tenant.set("a")
    try:
        await cache.set("x", "one")
        key = await files.put("alice", b"123")
        with pytest.raises(ValueError):
            await files.put("alice", b"1234")
        assert await files.get("bob", key) is None
        msg = await inbox.send("alice", "hello")
        assert not await inbox.mark_read("bob", msg)
        await audit.record("alice", "test")
        tenant.set("b")
        assert await audit.recent() == []
        assert await cache.get("x") is None
        assert not await files.delete("alice", key)
        assert await inbox.list("alice") == []
        tenant.set("a")
        assert await cache.get("x") == "one"
        await db.query("UPDATE cache SET expires=0")
        assert await cache.get("x") is None
        assert await cache.delete("x")
        assert await files.get("alice", key) == b"123"
        assert await files.delete("alice", key)
        assert await inbox.mark_read("alice", msg)
        assert (await inbox.list("alice"))[0]["seen"] == 1
    finally:
        tenant.reset(scope)


def test_account_tenant(tmp_path):
    s = cfg(
        tmp_path, "accounts", "tenancy", "rbac", "cache", role_permissions={"manager": ["view"]}
    )
    router = APIRouter()

    @router.get("/test", dependencies=[Depends(require_permission("view"))])
    async def read(request: Request):
        await request.app.state.cache.set("key", "1")
        return tenant.get()

    app = create_app(
        s, extensions=[Module("test", router, storage="store")], factory=lambda _: AsyncMock()
    )
    with TestClient(app) as c:
        assert c.post(BASE + "register", json=CREDS).status_code == 404

        async def provision():
            await app.state.accounts.create(**CREDS, org="one", roles=("manager",))

        c.portal.call(provision)
        pair = login(c)
        assert c.get("/api/v1/test", headers=header(pair)).json() == "one"


def test_revoke(tmp_path):
    with client(cfg(tmp_path, "accounts", open_registration=True)) as c:
        uid = register(c)
        pair = login(c)
        login(c)
        assert c.post(BASE + "logout-all", headers=header(pair)).json() == {"revoked": 2}
        pair = login(c)
        c.portal.call(c.app.state.accounts.set_active, uid, False)
        assert c.get(BASE + "me", headers=header(pair)).status_code == 401
        assert c.post(BASE + "login", json=CREDS).status_code == 401


def test_login_quota(tmp_path):
    with client(cfg(tmp_path, "accounts", auth_per_minute=1)) as c:
        assert c.post(BASE + "login", json={}).status_code == 422
        assert c.post(BASE + "login", json={}).status_code == 429
