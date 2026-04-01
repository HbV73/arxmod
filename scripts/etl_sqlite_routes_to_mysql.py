#!/usr/bin/env python3
"""ETL: legacy SQLite ``kv`` key ``routes`` -> MySQL ``routes_snapshot`` row id=1.

Requires DATABASE_URL and migration ``005_routes_snapshot_mysql``. No runtime import from desktop9.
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
from modules.routing.infrastructure.models import RoutesSnapshot

_SINGLETON_ID = 1


def _kv_get_routes(conn: sqlite3.Connection) -> dict:
    row = conn.execute("SELECT v FROM kv WHERE k = ?", ("routes",)).fetchone()
    if not row or row[0] is None:
        return {}
    try:
        data = json.loads(row[0])
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def load_routes_dict(sqlite_path: Path) -> dict:
    conn = sqlite3.connect(str(sqlite_path))
    try:
        return _kv_get_routes(conn)
    finally:
        conn.close()


def upsert_routes(session: Session, payload: dict) -> None:
    raw = json.dumps(payload, ensure_ascii=False)
    row = session.get(RoutesSnapshot, _SINGLETON_ID)
    if row is None:
        session.add(RoutesSnapshot(id=_SINGLETON_ID, payload_json=raw))
    else:
        row.payload_json = raw
    session.commit()


def main() -> int:
    p = argparse.ArgumentParser(description="ETL routes from legacy SQLite kv to MySQL routes_snapshot")
    p.add_argument("sqlite_db", type=Path, help="Path to legacy .db file")
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()

    if not args.sqlite_db.is_file():
        print(f"File not found: {args.sqlite_db}", file=sys.stderr)
        return 1

    payload = load_routes_dict(args.sqlite_db)
    print(f"Loaded routes dict with {len(payload)} top-level key(s)")

    if args.dry_run:
        return 0

    settings = get_settings()
    engine = create_sync_engine_from_settings(settings)
    factory = get_sync_session_factory(engine)
    session = factory()
    try:
        upsert_routes(session, payload)
        print("Upserted routes_snapshot id=1")
    finally:
        session.close()
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
