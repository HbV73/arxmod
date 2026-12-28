import asyncio
import hashlib
import hmac
import json
import re
import secrets
import time
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from kernel.config import Settings
from kernel.security import Principal, require_principal

from .local import Local


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def derive(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=32768, r=8, p=3, maxmem=67108864)


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(pattern="^[a-zA-Z0-9._@+-]{3,128}$")
    password: SecretStr = Field(min_length=12, max_length=256)


class Refresh(BaseModel):
    refresh_token: SecretStr = Field(min_length=40, max_length=128)


class Change(BaseModel):
    password: SecretStr = Field(min_length=12, max_length=256)
    new_password: SecretStr = Field(min_length=12, max_length=256)


class Reset(BaseModel):
    token: SecretStr = Field(min_length=40, max_length=128)
    new_password: SecretStr = Field(min_length=12, max_length=256)


def bearer(request: Request) -> str:
    values = request.headers.getlist("authorization")
    if len(values) != 1:
        return ""
    scheme, _, value = values[0].partition(" ")
    return value if scheme.lower() == "bearer" else ""


class Accounts:
    def __init__(self, db: Local, s: Settings):
        self.db, self.s = db, s
        self.slots = asyncio.Semaphore(2)

    async def hash_password(self, password: str, salt: bytes):
        async with self.slots:
            return await asyncio.to_thread(derive, password, salt)

    async def create(
        self, username: str, password: str, *, org: str = "", roles: tuple[str, ...] = ()
    ) -> str:
        credentials = Credentials(username=username, password=SecretStr(password))
        if self.db.scoped != bool(org) or (org and not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", org)):
            raise ValueError("Invalid tenant")
        if roles and ("rbac" not in self.s.features or set(roles) - self.s.role_permissions.keys()):
            raise ValueError("Invalid roles")
        uid, salt = "user-" + uuid4().hex, secrets.token_bytes(16)
        verifier = await self.hash_password(credentials.password.get_secret_value(), salt)
        created = await self.db.query(
            "INSERT OR IGNORE INTO accounts(id,login,salt,verifier,org,roles) VALUES(?,?,?,?,?,?) RETURNING id",
            uid,
            username.lower(),
            salt,
            verifier,
            org,
            json.dumps(roles),
        )
        if not created:
            raise HTTPException(409, "Cannot register this identity")
        return uid

    async def authenticate(self, request: Request) -> Principal | None:
        raw = bearer(request)
        if not raw.startswith("ax_"):
            return None
        rows = await self.db.query(
            """SELECT a.* FROM accounts a JOIN sessions s ON s.uid=a.id
            WHERE a.active=1 AND s.access=? AND s.deadline>? AND s.expires>?""",
            digest(raw),
            int(time.time()),
            int(time.time()),
        )
        if not rows or bool(rows[0]["org"]) != self.db.scoped:
            return None
        row = rows[0]
        roles = frozenset(json.loads(row["roles"])) if "rbac" in self.s.features else frozenset()
        perms = frozenset(p for r in roles for p in self.s.role_permissions.get(r, ()))
        return Principal(row["id"], perms, row["org"] or None, roles)

    async def issue(self, *, account=None, refresh: str | None = None):
        now = int(time.time())
        access, secret = "ax_" + secrets.token_urlsafe(32), secrets.token_urlsafe(48)
        deadline = now + self.s.access_seconds
        await self.db.query("DELETE FROM sessions WHERE expires<=?", now)
        if refresh is not None:
            rows = await self.db.query(
                """UPDATE sessions SET access=?,refresh=?,deadline=min(?,expires)
                WHERE refresh=? AND expires>? RETURNING uid,deadline""",
                digest(access),
                digest(secret),
                deadline,
                digest(refresh),
                now,
            )
        else:
            rows = await self.db.query(
                """INSERT INTO sessions SELECT ?,?,id,?,? FROM accounts
                WHERE active=1 AND id=? AND verifier=? RETURNING uid,deadline""",
                digest(access),
                digest(secret),
                deadline,
                now + self.s.session_seconds,
                account["id"],
                account["verifier"],
            )
        if not rows:
            raise HTTPException(401, "Invalid credentials")
        return {
            "access_token": access,
            "refresh_token": secret,
            "token_type": "bearer",
            "expires_in": rows[0]["deadline"] - now,
        }

    async def set_active(self, uid: str, active: bool) -> bool:
        return bool(
            await self.db.query("UPDATE accounts SET active=? WHERE id=? RETURNING id", active, uid)
        )

    async def set_roles(self, uid: str, roles: tuple[str, ...]) -> bool:
        if "rbac" not in self.s.features or set(roles) - self.s.role_permissions.keys():
            raise ValueError("Invalid roles")
        return bool(
            await self.db.query(
                "UPDATE accounts SET roles=? WHERE id=? RETURNING id", json.dumps(roles), uid
            )
        )

    async def reset_token(self, uid: str) -> str:
        """Trusted server only. Deliver through a verified private channel."""
        token = secrets.token_urlsafe(48)
        rows = await self.db.query(
            "INSERT OR REPLACE INTO resets SELECT id,?,? FROM accounts WHERE active=1 AND id=? RETURNING uid",
            digest(token),
            int(time.time()) + 900,
            uid,
        )
        if not rows:
            raise ValueError("Unknown account")
        return token

    async def replace(self, password: str, *, reset: str | None = None, account=None):
        salt = secrets.token_bytes(16)
        verifier = await self.hash_password(password, salt)
        if reset is not None:
            rows = await self.db.query(
                """UPDATE accounts SET salt=?,verifier=? WHERE id=(
                SELECT uid FROM resets WHERE token=? AND expires>?) RETURNING id""",
                salt,
                verifier,
                digest(reset),
                int(time.time()),
            )
        else:
            rows = await self.db.query(
                "UPDATE accounts SET salt=?,verifier=? WHERE active=1 AND id=? AND verifier=? RETURNING id",
                salt,
                verifier,
                account["id"],
                account["verifier"],
            )
        if not rows:
            raise HTTPException(401, "Invalid credentials")

    async def verify(self, column: str, value: str, password: str):
        sql = (
            "SELECT * FROM accounts WHERE active=1 AND login=?"
            if column == "login"
            else "SELECT * FROM accounts WHERE active=1 AND id=?"
        )
        rows = await self.db.query(sql, value)
        candidate = await self.hash_password(password, rows[0]["salt"] if rows else bytes(16))
        if (
            not rows
            or not hmac.compare_digest(candidate, rows[0]["verifier"])
            or bool(rows[0]["org"]) != self.db.scoped
        ):
            raise HTTPException(401, "Invalid credentials")
        return rows[0]


def routes(s: Settings):
    router = APIRouter(prefix="/api/v1/auth", tags=["accounts"])

    if s.open_registration:

        @router.post("/register", status_code=201)
        async def register(request: Request, body: Credentials):
            uid = await request.app.state.accounts.create(
                body.username, body.password.get_secret_value()
            )
            return {"id": uid}

    @router.post("/login")
    async def login(request: Request, body: Credentials):
        service = request.app.state.accounts
        row = await service.verify("login", body.username.lower(), body.password.get_secret_value())
        return await service.issue(account=row)

    @router.post("/refresh")
    async def refresh(request: Request, body: Refresh):
        return await request.app.state.accounts.issue(refresh=body.refresh_token.get_secret_value())

    @router.get("/me")
    async def me(user: Principal = Depends(require_principal)):
        return user

    @router.post("/logout")
    async def logout(request: Request, user: Principal = Depends(require_principal)):
        rows = await request.app.state.accounts.db.query(
            "DELETE FROM sessions WHERE access=? RETURNING uid", digest(bearer(request))
        )
        if not rows:
            raise HTTPException(401, "User session required")
        return {"revoked": True}

    @router.post("/logout-all")
    async def logout_all(request: Request, user: Principal = Depends(require_principal)):
        rows = await request.app.state.accounts.db.query(
            "DELETE FROM sessions WHERE uid=(SELECT uid FROM sessions WHERE access=?) RETURNING uid",
            digest(bearer(request)),
        )
        if not rows:
            raise HTTPException(401, "User session required")
        return {"revoked": len(rows)}

    @router.post("/password")
    async def change(request: Request, body: Change, user: Principal = Depends(require_principal)):
        service = request.app.state.accounts
        row = await service.verify("id", user.subject, body.password.get_secret_value())
        await service.replace(body.new_password.get_secret_value(), account=row)
        return {"changed": True}

    @router.post("/reset")
    async def reset(request: Request, body: Reset):
        await request.app.state.accounts.replace(
            body.new_password.get_secret_value(), reset=body.token.get_secret_value()
        )
        return {"changed": True}

    return router
