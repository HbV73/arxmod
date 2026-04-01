from __future__ import annotations

import pytest
from sqlalchemy import text

from kernel.config import get_settings
from kernel.persistence.engine import create_engine_from_settings


@pytest.fixture(scope="session")
def mysql_available() -> None:
    try:
        settings = get_settings()
        engine = create_engine_from_settings(settings)
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        engine.dispose()
    except Exception as exc:  # pragma: no cover
        pytest.skip(f"MySQL not reachable (set DATABASE_URL): {exc}")
