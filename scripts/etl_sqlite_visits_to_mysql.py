#!/usr/bin/env python3
"""One-way ETL: legacy desktop SQLite (.db) -> MySQL `visits`.

Reads either:
  - relational table `visits` (row keys = ORM column names), preserving `id` when present for idempotent merge; or
  - `kv` row k='visits' with JSON **array** of visit objects (legacy KV).

Write strategy: ``session.merge`` for each row. Rows from the relational table keep SQLite ``id``.
Rows from KV have no ``id``; each ETL run **inserts new rows** — re-running on KV-only data can duplicate
unless you truncate ``visits`` on MySQL first or add deduplication later.

Requires DATABASE_URL and applied Alembic migrations. Run from backend root:

  DATABASE_URL=mysql+asyncmy://... python scripts/etl_sqlite_visits_to_mysql.py /path/to/planner.db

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
from modules.visits.infrastructure.models import Visit


def _table_exists(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=? LIMIT 1",
        (name,),
    ).fetchone()
    return row is not None


def _kv_get_visits_array(conn: sqlite3.Connection) -> list | None:
    row = conn.execute("SELECT v FROM kv WHERE k = ?", ("visits",)).fetchone()
    if not row or row[0] is None:
        return None
    try:
        data = json.loads(row[0])
    except Exception:
        return None
    return data if isinstance(data, list) else None


def _normalize_visit_dict(d: object) -> dict:
    if not isinstance(d, dict):
        d = {}
    cn = int(d.get("cn") or d.get("CN") or d.get("customer_no") or 0)
    vdate = str(d.get("visit_date") or d.get("date") or d.get("visitDate") or "").strip()
    kg = float(d.get("collected_kg") or d.get("kg") or 0.0)
    return {
        "cn": cn,
        "visit_date": vdate,
        "collected_kg": kg,
        "created_at": str(d.get("created_at") or ""),
        "created_by": str(d.get("created_by") or "dispatcher"),
    }


def _visits_from_sqlite_table(conn: sqlite3.Connection) -> list[Visit]:
    cur = conn.execute("SELECT * FROM visits")
    cols = [d[0] for d in cur.description]
    out: list[Visit] = []
    for vals in cur.fetchall():
        row = dict(zip(cols, vals))
        v = Visit()
        for key, val in row.items():
            if not hasattr(Visit, key):
                continue
            if val is None:
                continue
            setattr(v, key, val)
        if getattr(v, "cn", None) and getattr(v, "visit_date", None):
            out.append(v)
    return out


def _visits_from_kv(arr: list) -> list[Visit]:
    out: list[Visit] = []
    for item in arr or []:
        d = _normalize_visit_dict(item)
        if not d["cn"] or not d["visit_date"]:
            continue
        v = Visit()
        v.cn = d["cn"]
        v.visit_date = d["visit_date"]
        v.collected_kg = d["collected_kg"]
        v.created_at = d["created_at"]
        v.created_by = d["created_by"]
        out.append(v)
    return out


def load_visits_from_sqlite(path: Path) -> list[Visit]:
    conn = sqlite3.connect(str(path))
    try:
        if _table_exists(conn, "visits"):
            rows = conn.execute("SELECT COUNT(*) FROM visits").fetchone()
            n = int(rows[0] or 0) if rows else 0
            if n > 0:
                return _visits_from_sqlite_table(conn)
        blob = _kv_get_visits_array(conn)
        if blob:
            return _visits_from_kv(blob)
    finally:
        conn.close()
    return []


def upsert_all(session: Session, visits: list[Visit]) -> int:
    n = 0
    for v in visits:
        session.merge(v)
        n += 1
    session.commit()
    return n


def main() -> int:
    p = argparse.ArgumentParser(description="ETL visits from legacy SQLite to MySQL")
    p.add_argument("sqlite_db", type=Path, help="Path to legacy .db file")
    p.add_argument("--dry-run", action="store_true", help="Load and count only; no MySQL writes")
    args = p.parse_args()

    if not args.sqlite_db.is_file():
        print(f"File not found: {args.sqlite_db}", file=sys.stderr)
        return 1

    visits = load_visits_from_sqlite(args.sqlite_db)
    print(f"Loaded {len(visits)} visit row(s) from SQLite")

    if args.dry_run:
        return 0

    settings = get_settings()
    engine = create_sync_engine_from_settings(settings)
    factory = get_sync_session_factory(engine)
    session = factory()
    try:
        n = upsert_all(session, visits)
        print(f"Merged {n} row(s) into MySQL")
    finally:
        session.close()
        engine.dispose()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
