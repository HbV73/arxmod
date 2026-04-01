#!/usr/bin/env python3
"""Run all legacy SQLite -> MySQL ETL scripts in dependency order.

Usage:
  DATABASE_URL=mysql+asyncmy://... python scripts/etl_sqlite_all_to_mysql.py /path/to/planner.db
  python scripts/etl_sqlite_all_to_mysql.py /path/to/planner.db --dry-run
  python scripts/etl_sqlite_all_to_mysql.py /path/to/planner.db --recompute-metrics

Requires ``alembic upgrade head`` first. Does not import desktop9.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_SCRIPTS = [
    "etl_sqlite_customers_to_mysql.py",
    "etl_sqlite_visits_to_mysql.py",
    "etl_sqlite_callins_to_mysql.py",
    "etl_sqlite_settings_to_mysql.py",
    "etl_sqlite_routes_to_mysql.py",
    "etl_sqlite_operational_tasks_to_mysql.py",
    "etl_sqlite_customer_metrics_to_mysql.py",
]


def main() -> int:
    p = argparse.ArgumentParser(description="Run full legacy ETL chain")
    p.add_argument("sqlite_db", type=Path)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument(
        "--recompute-metrics",
        action="store_true",
        help="After ETL, run recompute_customer_metrics_mysql.py (visit-derived fields)",
    )
    args = p.parse_args()

    if not args.sqlite_db.is_file():
        print(f"File not found: {args.sqlite_db}", file=sys.stderr)
        return 1

    extra = ["--dry-run"] if args.dry_run else []
    for name in _SCRIPTS:
        script = _ROOT / "scripts" / name
        cmd = [sys.executable, str(script), str(args.sqlite_db), *extra]
        print("+", " ".join(cmd))
        r = subprocess.run(cmd, cwd=str(_ROOT))
        if r.returncode != 0:
            return r.returncode

    if args.recompute_metrics and not args.dry_run:
        rcmd = [sys.executable, str(_ROOT / "scripts" / "recompute_customer_metrics_mysql.py")]
        print("+", " ".join(rcmd))
        r = subprocess.run(rcmd, cwd=str(_ROOT))
        if r.returncode != 0:
            return r.returncode

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
