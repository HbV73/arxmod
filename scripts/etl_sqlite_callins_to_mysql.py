#!/usr/bin/env python3
"""One-way ETL: legacy desktop SQLite (.db) -> MySQL `callins` + `callin_orders`.

Reads either:
  - relational tables `callins` and `callin_orders` (preferred when `callins` is non-empty);
    preserves ``id`` / ``callin_id`` for idempotent ``merge``; or
  - `kv` row k='callins' with JSON **list** of call-in dicts (legacy KV).

KV list items use the same shape as desktop9 ``database/repository.replace_callins`` / relational rows / ``services/api_data.get_callins`` (e.g. ``call_date`` or ``date``).
**Order lines** are not stored in KV; they are only loaded from the relational ``callin_orders`` table.

Write order: merge all **callins** first, then **callin_orders** (FK). Re-running ETL on KV-only data
without stable ``id`` values may insert duplicate call-ins (same as visits KV path).

Requires DATABASE_URL and Alembic through ``003_callins_mysql``. Run from backend root:

  DATABASE_URL=mysql+asyncmy://... python scripts/etl_sqlite_callins_to_mysql.py /path/to/planner.db

No runtime import from desktop9.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from sqlalchemy.orm import Session

from kernel.config import get_settings
from kernel.persistence.engine import create_sync_engine_from_settings
from kernel.persistence.session import get_sync_session_factory
from modules.callins.infrastructure.models import CallIn, CallInOrder


def _table_exists(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=? LIMIT 1",
        (name,),
    ).fetchone()
    return row is not None


def _kv_get_callins_list(conn: sqlite3.Connection) -> list | None:
    row = conn.execute("SELECT v FROM kv WHERE k = ?", ("callins",)).fetchone()
    if not row or row[0] is None:
        return None
    try:
        data = json.loads(row[0])
    except Exception:
        return None
    return data if isinstance(data, list) else None


def _float(d: dict, key: str, default: float) -> float:
    try:
        v = d.get(key, default)
        return float(v) if v is not None else default
    except (TypeError, ValueError):
        return default


def _callin_from_kv_item(d: object) -> CallIn | None:
    if not isinstance(d, dict):
        return None
    cn = int(d.get("cn") or 0)
    call_date = str(d.get("call_date") or d.get("date") or "").strip()
    if not cn or not call_date:
        return None
    c = CallIn()
    if d.get("id") is not None:
        try:
            c.id = int(d["id"])
        except (TypeError, ValueError):
            pass
    c.cn = cn
    c.call_date = call_date
    c.note = str(d.get("note") or "")
    c.created_at = str(d.get("created_at") or "")
    c.created_by = str(d.get("created_by") or "dispatcher")
    c.status = str(d.get("status") or "")
    c.planned_day = str(d.get("planned_day") or "")
    c.planned_visit = str(d.get("planned_visit") or "")
    c.planned_date = str(d.get("planned_date") or "")
    c.planned_week_start = str(d.get("planned_week_start") or "")
    c.driver_id = str(d.get("driver_id") or "")
    c.actual_visit = str(d.get("actual_visit") or "")
    c.outcome = str(d.get("outcome") or "")
    c.outcome_at = str(d.get("outcome_at") or "")
    c.declared_kg = _float(d, "declared_kg", 0.0)
    c.declared_fill_pct = _float(d, "declared_fill_pct", 100.0)
    return c


def _callins_from_sqlite_table(conn: sqlite3.Connection) -> list[CallIn]:
    cur = conn.execute("SELECT * FROM callins")
    cols = [d[0] for d in cur.description]
    out: list[CallIn] = []
    for vals in cur.fetchall():
        row = dict(zip(cols, vals))
        c = CallIn()
        for key, val in row.items():
            if not hasattr(CallIn, key):
                continue
            if val is None:
                continue
            setattr(c, key, val)
        if getattr(c, "cn", None) and getattr(c, "call_date", None) is not None:
            out.append(c)
    return out


def _orders_from_sqlite_table(conn: sqlite3.Connection) -> list[CallInOrder]:
    if not _table_exists(conn, "callin_orders"):
        return []
    cur = conn.execute("SELECT * FROM callin_orders")
    cols = [d[0] for d in cur.description]
    out: list[CallInOrder] = []
    for vals in cur.fetchall():
        row = dict(zip(cols, vals))
        o = CallInOrder()
        for key, val in row.items():
            if not hasattr(CallInOrder, key):
                continue
            if val is None:
                continue
            setattr(o, key, val)
        if getattr(o, "callin_id", None):
            out.append(o)
    return out


def _callins_from_kv(arr: list) -> list[CallIn]:
    out: list[CallIn] = []
    for item in arr or []:
        c = _callin_from_kv_item(item)
        if c:
            out.append(c)
    return out


def load_callins_and_orders_from_sqlite(path: Path) -> tuple[list[CallIn], list[CallInOrder]]:
    conn = sqlite3.connect(str(path))
    try:
        if _table_exists(conn, "callins"):
            rows = conn.execute("SELECT COUNT(*) FROM callins").fetchone()
            n = int(rows[0] or 0) if rows else 0
            if n > 0:
                callins = _callins_from_sqlite_table(conn)
                orders = _orders_from_sqlite_table(conn)
                return callins, orders
        blob = _kv_get_callins_list(conn)
        if blob:
            return _callins_from_kv(blob), []
    finally:
        conn.close()
    return [], []


def upsert_all(session: Session, callins: list[CallIn], orders: list[CallInOrder]) -> tuple[int, int]:
    nc = 0
    for c in callins:
        session.merge(c)
        nc += 1
    no = 0
    for o in orders:
        session.merge(o)
        no += 1
    session.commit()
    return nc, no


def main() -> int:
    p = argparse.ArgumentParser(description="ETL call-ins from legacy SQLite to MySQL")
    p.add_argument("sqlite_db", type=Path, help="Path to legacy .db file")
    p.add_argument("--dry-run", action="store_true", help="Load and count only; no MySQL writes")
    args = p.parse_args()

    if not args.sqlite_db.is_file():
        print(f"File not found: {args.sqlite_db}", file=sys.stderr)
        return 1

    callins, orders = load_callins_and_orders_from_sqlite(args.sqlite_db)
    print(f"Loaded {len(callins)} call-in(s) and {len(orders)} order line(s) from SQLite")

    if args.dry_run:
        return 0

    settings = get_settings()
    engine = create_sync_engine_from_settings(settings)
    factory = get_sync_session_factory(engine)
    session = factory()
    try:
        nc, no = upsert_all(session, callins, orders)
        print(f"Merged {nc} call-in(s) and {no} order line(s) into MySQL")
    finally:
        session.close()
        engine.dispose()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
