"""One local SQLite file shared by API and worker processes on one host."""

import asyncio
import json
import sqlite3
import time
import uuid
from contextlib import closing
from typing import Any

import structlog

from .access import current_tenant, tenant
from .events import Handler
from .sqlite_setup import initialize


class Jobs:
    def __init__(self, path: str, scoped: bool = False, scheduler: bool = False):
        self.path = path
        self.scoped = scoped
        self.scheduler = scheduler
        self.handlers: dict[str, Handler] = {}
        self.schedules: dict[str, tuple[str, str, int, str | None]] = {}
        initialize(
            path,
            """
        CREATE TABLE IF NOT EXISTS jobs(
            id TEXT PRIMARY KEY, name TEXT, payload TEXT, scope TEXT, due REAL,
            attempts INTEGER DEFAULT 0, owner TEXT, failed INTEGER DEFAULT 0);
        CREATE INDEX IF NOT EXISTS pending ON jobs(failed,due);
        CREATE TABLE IF NOT EXISTS schedules(id TEXT PRIMARY KEY, due REAL);
        """,
        )

    def _execute(self, sql, *params):
        with closing(sqlite3.connect(self.path)) as db, db:
            return db.execute(sql, params).fetchone()

    def register(self, name: str, handler: Handler) -> None:
        if not name or name in self.handlers:
            raise ValueError("Invalid or duplicate job")
        self.handlers[name] = handler

    def every(
        self,
        key: str,
        name: str,
        seconds: int,
        payload: dict[str, Any],
        *,
        scope: str | None = None,
    ) -> None:
        if not self.scheduler or seconds < 1 or key in self.schedules or name not in self.handlers:
            raise ValueError("Invalid or disabled schedule")
        if bool(scope) != self.scoped:
            raise ValueError("Check scheduled tenant")
        self.schedules[key] = (name, json.dumps(payload, allow_nan=False), seconds, scope)

    async def enqueue(self, name: str, payload: dict[str, Any], delay: int = 0) -> str:
        if name not in self.handlers or delay < 0:
            raise ValueError("Invalid job or delay")
        ident = uuid.uuid4().hex
        await asyncio.to_thread(
            self._execute,
            "INSERT INTO jobs(id,name,payload,scope,due) VALUES(?,?,?,?,?)",
            ident,
            name,
            json.dumps(payload, allow_nan=False),
            current_tenant() if self.scoped else None,
            time.time() + delay,
        )
        return ident

    def _claim(self, now: float, owner: str):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            for key, (name, payload, interval, scope) in self.schedules.items():
                changed = db.execute(
                    """INSERT INTO schedules VALUES(?,?) ON CONFLICT(id)
                DO UPDATE SET due=excluded.due WHERE schedules.due<=?""",
                    (key, now + interval, now),
                )
                if changed.rowcount:
                    db.execute(
                        "INSERT INTO jobs(id,name,payload,scope,due) VALUES(?,?,?,?,?)",
                        (uuid.uuid4().hex, name, payload, scope, now),
                    )
            db.execute("UPDATE jobs SET failed=1 WHERE failed=0 AND attempts>=3 AND due<=?", (now,))
            return db.execute(
                """UPDATE jobs SET owner=?,due=?,attempts=attempts+1
                WHERE id=(SELECT id FROM jobs WHERE failed=0 AND due<=? ORDER BY due LIMIT 1)
                RETURNING id,name,payload,scope,attempts""",
                (owner, now + 90, now),
            ).fetchone()

    async def run_one(self) -> bool:
        owner = uuid.uuid4().hex
        row = await asyncio.to_thread(self._claim, time.time(), owner)
        if not row:
            return False
        ident, name, payload, scope, attempts = row
        token = tenant.set(scope)
        try:
            if bool(scope) != self.scoped:
                raise ValueError("Tenant mismatch")
            async with asyncio.timeout(60):
                await self.handlers[name](json.loads(payload))
        except Exception as exc:
            structlog.get_logger().warning(
                "job_failed", job=ident, attempt=attempts, kind=type(exc).__name__
            )
            await asyncio.to_thread(
                self._execute,
                "UPDATE jobs SET due=?,failed=? WHERE id=? AND owner=?",
                time.time() + 2**attempts,
                attempts >= 3,
                ident,
                owner,
            )
        else:
            await asyncio.to_thread(
                self._execute, "DELETE FROM jobs WHERE id=? AND owner=?", ident, owner
            )
        finally:
            tenant.reset(token)
        return True
