#!/usr/bin/env python3
"""One-way ETL: legacy desktop SQLite (.db) -> MySQL `customers`.

Reads either:
  - relational table `customers` (row keys = ORM column names), or
  - `kv` row k='customers' with JSON object { "cn_str": { ... }, ... } (legacy KV).

Requires DATABASE_URL and applied Alembic migrations. Run from repo root:

  DATABASE_URL=mysql+asyncmy://... python scripts/etl_sqlite_customers_to_mysql.py /path/to/planner.db

No runtime import from desktop9.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

# Allow running without editable install: add repo root to path
_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from sqlalchemy.orm import Session

from kernel.config import get_settings
from kernel.persistence.engine import create_sync_engine_from_settings
from kernel.persistence.session import get_sync_session_factory
from modules.customers.infrastructure.models import Customer


def _table_exists(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=? LIMIT 1",
        (name,),
    ).fetchone()
    return row is not None


def _kv_get_customers(conn: sqlite3.Connection) -> dict | None:
    row = conn.execute("SELECT v FROM kv WHERE k = ?", ("customers",)).fetchone()
    if not row or row[0] is None:
        return None
    try:
        return json.loads(row[0])
    except Exception:
        return None


def _customers_from_sqlite_table(conn: sqlite3.Connection) -> list[Customer]:
    cur = conn.execute("SELECT * FROM customers")
    cols = [d[0] for d in cur.description]
    out: list[Customer] = []
    for vals in cur.fetchall():
        row = dict(zip(cols, vals))
        c = Customer()
        for key, val in row.items():
            if not hasattr(Customer, key):
                continue
            if val is None:
                continue
            setattr(c, key, val)
        if getattr(c, "cn", None):
            out.append(c)
    return out


def _customers_from_kv(blob: dict) -> list[Customer]:
    out: list[Customer] = []
    for _k, v in (blob or {}).items():
        if not isinstance(v, dict):
            continue
        d = dict(v)
        if "cn" not in d and _k.isdigit():
            d["cn"] = int(_k)
        try:
            out.append(Customer.from_legacy_dict(d))
        except Exception as e:
            print(f"WARN skip customer key={_k!r}: {e}", file=sys.stderr)
    return out


def load_customers_from_sqlite(path: Path) -> list[Customer]:
    conn = sqlite3.connect(str(path))
    try:
        if _table_exists(conn, "customers"):
            rows = conn.execute("SELECT COUNT(*) FROM customers").fetchone()
            n = int(rows[0] or 0) if rows else 0
            if n > 0:
                return _customers_from_sqlite_table(conn)
        blob = _kv_get_customers(conn)
        if blob:
            return _customers_from_kv(blob)
    finally:
        conn.close()
    return []


def upsert_all(session: Session, customers: list[Customer]) -> int:
    n = 0
    for c in customers:
        if not c.cn:
            continue
        session.merge(c)
        n += 1
    session.commit()
    return n


def main() -> int:
    p = argparse.ArgumentParser(description="ETL customers from legacy SQLite to MySQL")
    p.add_argument("sqlite_db", type=Path, help="Path to legacy .db file")
    p.add_argument("--dry-run", action="store_true", help="Load and count only; no MySQL writes")
    args = p.parse_args()

    if not args.sqlite_db.is_file():
        print(f"File not found: {args.sqlite_db}", file=sys.stderr)
        return 1

    customers = load_customers_from_sqlite(args.sqlite_db)
    print(f"Loaded {len(customers)} customer row(s) from SQLite")

    if args.dry_run:
        return 0

    settings = get_settings()
    engine = create_sync_engine_from_settings(settings)
    factory = get_sync_session_factory(engine)
    session = factory()
    try:
        n = upsert_all(session, customers)
        print(f"Upserted {n} row(s) into MySQL")
    finally:
        session.close()
        engine.dispose()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
