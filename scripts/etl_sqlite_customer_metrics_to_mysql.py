#!/usr/bin/env python3
"""ETL: legacy SQLite customer_metrics table -> MySQL.

Use when the desktop DB already has a populated customer_metrics table.
If empty, run recompute_customer_metrics_mysql.py after visits are loaded.

Requires DATABASE_URL and migration 007. No runtime import from desktop9.
"""
from __future__ import annotations

import argparse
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
from modules.customer_metrics.infrastructure.models import CustomerMetric


def _table_exists(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=? LIMIT 1",
        (name,),
    ).fetchone()
    return row is not None


def load_metrics_from_sqlite(path: Path) -> list[CustomerMetric]:
    conn = sqlite3.connect(str(path))
    try:
        if not _table_exists(conn, "customer_metrics"):
            return []
        n = conn.execute("SELECT COUNT(*) FROM customer_metrics").fetchone()
        if not n or int(n[0] or 0) == 0:
            return []
        cur = conn.execute("SELECT * FROM customer_metrics")
        cols = [d[0] for d in cur.description]
        out: list[CustomerMetric] = []
        for vals in cur.fetchall():
            row = dict(zip(cols, vals))
            m = CustomerMetric()
            for key, val in row.items():
                if not hasattr(CustomerMetric, key):
                    continue
                if val is None:
                    continue
                setattr(m, key, val)
            if getattr(m, "cn", None):
                out.append(m)
        return out
    finally:
        conn.close()


def upsert_all(session: Session, rows: list[CustomerMetric]) -> int:
    n = 0
    for m in rows:
        session.merge(m)
        n += 1
    session.commit()
    return n


def main() -> int:
    p = argparse.ArgumentParser(description="ETL customer_metrics from legacy SQLite to MySQL")
    p.add_argument("sqlite_db", type=Path)
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()

    if not args.sqlite_db.is_file():
        print(f"File not found: {args.sqlite_db}", file=sys.stderr)
        return 1

    rows = load_metrics_from_sqlite(args.sqlite_db)
    print(f"Loaded {len(rows)} customer_metrics row(s)")

    if args.dry_run:
        return 0

    settings = get_settings()
    engine = create_sync_engine_from_settings(settings)
    factory = get_sync_session_factory(engine)
    session = factory()
    try:
        n = upsert_all(session, rows)
        print(f"Merged {n} row(s) into MySQL")
    finally:
        session.close()
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
