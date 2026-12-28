"""Small single-host services. Each call owns its connection and transaction."""

import asyncio
import os
import sqlite3
import time
from contextlib import closing
from uuid import uuid4

from kernel.extensions.access import current_tenant

SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts(
 id TEXT PRIMARY KEY, login TEXT UNIQUE, salt BLOB, verifier BLOB, org TEXT, roles TEXT,active INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS sessions(
 access TEXT PRIMARY KEY, refresh TEXT UNIQUE, uid TEXT, deadline INTEGER, expires INTEGER);
CREATE INDEX IF NOT EXISTS by_expiry ON sessions(expires);
CREATE INDEX IF NOT EXISTS by_uid ON sessions(uid);
CREATE TABLE IF NOT EXISTS resets(uid TEXT PRIMARY KEY, token TEXT UNIQUE, expires INTEGER);
CREATE TRIGGER IF NOT EXISTS invalidate AFTER UPDATE OF verifier,active,roles ON accounts BEGIN
 DELETE FROM resets WHERE uid=NEW.id;
 DELETE FROM sessions WHERE uid=NEW.id;
END;
CREATE TABLE IF NOT EXISTS cache(org TEXT,k TEXT,v TEXT,expires REAL, PRIMARY KEY(org,k));
CREATE INDEX IF NOT EXISTS expiry ON cache(expires);
CREATE TABLE IF NOT EXISTS files(id TEXT PRIMARY KEY,org TEXT,owner TEXT,data BLOB);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY,org TEXT,actor TEXT,event TEXT,created REAL);
CREATE INDEX IF NOT EXISTS audit_org ON audit(org,id);
CREATE TABLE IF NOT EXISTS inbox(id INTEGER PRIMARY KEY,org TEXT,recipient TEXT,message TEXT,seen INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS inbox_owner ON inbox(org,recipient,id);
CREATE TABLE IF NOT EXISTS limits(bucket TEXT PRIMARY KEY,until INTEGER,n INTEGER);
CREATE INDEX IF NOT EXISTS limits_expiry ON limits(until);
"""


class Local:
    def __init__(self, path: str, scoped: bool):
        self.path = path
        self.scoped = scoped
        os.close(os.open(path, os.O_CREAT | os.O_RDWR, 0o600))
        with closing(sqlite3.connect(path)) as db:
            db.executescript(SCHEMA)

    def org(self) -> str:
        return current_tenant() if self.scoped else ""

    def _query(self, sql, params):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.row_factory = sqlite3.Row
            return [dict(row) for row in db.execute(sql, params)]

    async def query(self, sql: str, *params):
        return await asyncio.to_thread(self._query, sql, params)


class Cache:
    def __init__(self, db: Local):
        self.db = db

    async def set(self, key: str, value: str, ttl: int = 300):
        if ttl <= 0 or len(value.encode()) > 1048576:
            raise ValueError("Invalid cache TTL or value size")
        org = self.db.org()
        await self.db.query("DELETE FROM cache WHERE expires<=?", time.time())
        await self.db.query(
            "INSERT OR REPLACE INTO cache VALUES(?,?,?,?)", org, key, value, time.time() + ttl
        )

    async def get(self, key: str) -> str | None:
        rows = await self.db.query(
            "SELECT v FROM cache WHERE org=? AND k=? AND expires>?", self.db.org(), key, time.time()
        )
        return rows[0]["v"] if rows else None

    async def delete(self, key: str) -> bool:
        return bool(
            await self.db.query(
                "DELETE FROM cache WHERE org=? AND k=? RETURNING k", self.db.org(), key
            )
        )


class Files:
    def __init__(self, db: Local, limit: int):
        self.db, self.limit = db, limit

    async def put(self, owner: str, data: bytes) -> str:
        if not owner or not isinstance(data, bytes) or len(data) > self.limit:
            raise ValueError("Invalid file or size")
        key = uuid4().hex
        await self.db.query("INSERT INTO files VALUES(?,?,?,?)", key, self.db.org(), owner, data)
        return key

    async def get(self, owner: str, key: str) -> bytes | None:
        rows = await self.db.query(
            "SELECT data FROM files WHERE org=? AND owner=? AND id=?", self.db.org(), owner, key
        )
        return rows[0]["data"] if rows else None

    async def delete(self, owner: str, key: str) -> bool:
        return bool(
            await self.db.query(
                "DELETE FROM files WHERE org=? AND owner=? AND id=? RETURNING id",
                self.db.org(),
                owner,
                key,
            )
        )


class Inbox:
    def __init__(self, db: Local):
        self.db = db

    async def send(self, recipient: str, message: str) -> int:
        if not recipient or not 1 <= len(message) <= 4096:
            raise ValueError("Missing recipient or invalid message")
        rows = await self.db.query(
            "INSERT INTO inbox(org,recipient,message) VALUES(?,?,?) RETURNING id",
            self.db.org(),
            recipient,
            message,
        )
        return rows[0]["id"]

    async def list(self, recipient: str, before: int = 2**63 - 1):
        return await self.db.query(
            "SELECT id,message,seen FROM inbox WHERE org=? AND recipient=? AND id<? ORDER BY id DESC LIMIT 100",
            self.db.org(),
            recipient,
            before,
        )

    async def mark_read(self, recipient: str, key: int) -> bool:
        return bool(
            await self.db.query(
                "UPDATE inbox SET seen=1 WHERE org=? AND recipient=? AND id=? RETURNING id",
                self.db.org(),
                recipient,
                key,
            )
        )


class Audit:
    def __init__(self, db: Local):
        self.db = db

    async def record(self, actor: str, event: str):
        await self._write(self.db.org(), actor, event)

    async def _write(self, org: str, actor: str, event: str):
        await self.db.query(
            "INSERT INTO audit(org,actor,event,created) VALUES(?,?,?,?)",
            org,
            actor,
            event,
            time.time(),
        )

    async def recent(self, before: int = 2**63 - 1):
        return await self.db.query(
            "SELECT id,actor,event,created FROM audit WHERE org=? AND id<? ORDER BY id DESC LIMIT 100",
            self.db.org(),
            before,
        )


async def throttle(db: Local, bucket: str, maximum: int) -> int:
    now = int(time.time())
    until = now - now % 60 + 60
    await db.query("DELETE FROM limits WHERE until<=?", now)
    rows = await db.query(
        """INSERT INTO limits VALUES(?,?,1) ON CONFLICT(bucket)
        DO UPDATE SET n=limits.n+1 RETURNING n""",
        bucket,
        until,
    )
    return until - now if rows[0]["n"] > maximum else 0
