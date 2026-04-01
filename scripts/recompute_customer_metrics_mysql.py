#!/usr/bin/env python3
"""Recompute visit-derived fields in MySQL customer_metrics from the visits table.

Fills or updates rows for every customer number (cn) that appears in visits:
last_visit_date, visit_count, avg_interval_days (mean gap between consecutive visit dates),
days_since_last_visit (vs UTC today). CRM fields (health_label, engagement_score, etc.) are
left unchanged if a row already exists; otherwise defaulted to empty/zero.

Run after customers + visits are loaded. Requires DATABASE_URL and migration 007.

  DATABASE_URL=mysql+asyncmy://... python scripts/recompute_customer_metrics_mysql.py
"""
from __future__ import annotations

import datetime as dt
import sys
from collections import defaultdict
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from sqlalchemy import select
from sqlalchemy.orm import Session

from kernel.config import get_settings
from kernel.persistence.engine import create_sync_engine_from_settings
from kernel.persistence.session import get_sync_session_factory
from modules.customer_metrics.infrastructure.models import CustomerMetric
from modules.visits.infrastructure.models import Visit


def _parse_date(s: str) -> dt.date | None:
    s = (s or "").strip()[:10]
    if len(s) < 10:
        return None
    try:
        return dt.date.fromisoformat(s)
    except ValueError:
        return None


def recompute(session: Session) -> int:
    stmt = select(Visit.cn, Visit.visit_date).order_by(Visit.cn, Visit.visit_date)
    rows = session.execute(stmt).all()
    by_cn: dict[int, list[str]] = defaultdict(list)
    for cn, vdate in rows:
        if cn:
            by_cn[int(cn)].append(vdate or "")

    today_d = dt.datetime.now(dt.timezone.utc).date()
    now_iso = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()

    n = 0
    for cn, dates in by_cn.items():
        parsed = [d for d in (_parse_date(x) for x in dates) if d is not None]
        if not parsed:
            continue
        parsed.sort()
        last = parsed[-1]
        visit_count = len(parsed)
        if visit_count >= 2:
            gaps = [(parsed[i] - parsed[i - 1]).days for i in range(1, len(parsed))]
            avg_interval = sum(gaps) / len(gaps) if gaps else 0.0
        else:
            avg_interval = 0.0
        days_since = (today_d - last).days

        existing = session.get(CustomerMetric, cn)
        if existing is None:
            m = CustomerMetric(
                cn=cn,
                last_visit_date=last.isoformat(),
                visit_count=visit_count,
                avg_interval_days=avg_interval,
                days_since_last_visit=days_since,
                health_label="",
                last_contact_date="",
                contact_count_30d=0,
                engagement_score=0,
                lifecycle_state="",
                updated_at=now_iso,
            )
            session.merge(m)
        else:
            existing.last_visit_date = last.isoformat()
            existing.visit_count = visit_count
            existing.avg_interval_days = avg_interval
            existing.days_since_last_visit = days_since
            existing.updated_at = now_iso
            session.merge(existing)
        n += 1

    session.commit()
    return n


def main() -> int:
    settings = get_settings()
    engine = create_sync_engine_from_settings(settings)
    factory = get_sync_session_factory(engine)
    session = factory()
    try:
        n = recompute(session)
        today_s = dt.datetime.now(dt.timezone.utc).date().isoformat()
        print(f"Upserted metrics for {n} customer(s) based on visits (today={today_s})")
    finally:
        session.close()
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
