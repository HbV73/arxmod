from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from api_server import app
from kernel.config import get_settings
from kernel.persistence.engine import create_sync_engine_from_settings
from kernel.security.passwords import hash_password

# ---------------------------------------------------------------------------
# Test constants
# ---------------------------------------------------------------------------
ADMIN_USERNAME = "admin@test.local"
ADMIN_PASSWORD = "TestAdminPass123"
ADMIN_FULL_NAME = "Test Admin"


# ---------------------------------------------------------------------------
# Session-scoped: MySQL reachability check
# ---------------------------------------------------------------------------
@pytest.fixture(scope="session")
def mysql_available() -> None:
    """Skip entire session if MySQL is unreachable."""
    try:
        settings = get_settings()
        engine = create_sync_engine_from_settings(settings)
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        engine.dispose()
    except Exception as exc:  # pragma: no cover
        pytest.skip(f"MySQL not reachable (set DATABASE_URL): {exc}")


# ---------------------------------------------------------------------------
# Module-scoped: TestClient with lifespan (DB engine + session factory ready)
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def client(mysql_available):
    """Yield a TestClient whose lifespan has initialized the DB engine."""
    with TestClient(app) as c:
        yield c


# ---------------------------------------------------------------------------
# Module-scoped: Seed an admin user + role + permissions via sync SQL
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def seeded_admin(mysql_available):
    """Insert admin user, role, and core permissions directly into MySQL.

    Returns dict with ``user_id``, ``username``, ``password``.
    Cleans auth tables first to ensure idempotency.
    """
    settings = get_settings()
    engine = create_sync_engine_from_settings(settings)
    pw_hash = hash_password(ADMIN_PASSWORD)

    now = text("NOW()")

    with engine.connect() as conn:
        # Clean in FK-safe order
        conn.execute(text("DELETE FROM auth_refresh_tokens"))
        conn.execute(text("DELETE FROM auth_user_roles"))
        conn.execute(text("DELETE FROM auth_role_permissions"))
        conn.execute(text("DELETE FROM auth_users"))
        conn.execute(text("DELETE FROM auth_roles"))
        conn.execute(text("DELETE FROM auth_permissions"))

        # Insert admin user
        conn.execute(
            text(
                "INSERT INTO auth_users (email, full_name, password_hash, is_active, created_at, updated_at) "
                "VALUES (:email, :name, :pw, 1, NOW(), NOW())"
            ),
            {"email": ADMIN_USERNAME, "name": ADMIN_FULL_NAME, "pw": pw_hash},
        )
        user_id = conn.execute(text("SELECT LAST_INSERT_ID()")).scalar()

        # Insert admin role
        conn.execute(
            text(
                "INSERT INTO auth_roles (name, description, created_at) "
                "VALUES ('admin', 'System administrator', NOW())"
            )
        )
        role_id = conn.execute(text("SELECT LAST_INSERT_ID()")).scalar()

        # Insert core permissions
        for code, desc in [
            ("auth.manage_users", "Manage user lifecycle"),
            ("auth.manage_roles", "Manage roles and permissions"),
            ("auth.admin", "Superuser bypass"),
        ]:
            conn.execute(
                text(
                    "INSERT INTO auth_permissions (code, description, created_at) "
                    "VALUES (:code, :desc, NOW())"
                ),
                {"code": code, "desc": desc},
            )
            perm_id = conn.execute(text("SELECT LAST_INSERT_ID()")).scalar()
            conn.execute(
                text("INSERT INTO auth_role_permissions (role_id, permission_id) VALUES (:rid, :pid)"),
                {"rid": role_id, "pid": perm_id},
            )

        # Assign role to user
        conn.execute(
            text("INSERT INTO auth_user_roles (user_id, role_id) VALUES (:uid, :rid)"),
            {"uid": user_id, "rid": role_id},
        )
        conn.commit()

    engine.dispose()
    return {"user_id": user_id, "username": ADMIN_USERNAME, "password": ADMIN_PASSWORD}


# ---------------------------------------------------------------------------
# Module-scoped: Login the seeded admin and return tokens
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def admin_tokens(client, seeded_admin):
    """Login the seeded admin and return ``{access_token, refresh_token}``."""
    r = client.post(
        "/api/v1/auth/login",
        json={"username": seeded_admin["username"], "password": seeded_admin["password"]},
    )
    assert r.status_code == 200, f"Admin login failed: {r.text}"
    data = r.json()["data"]
    return {"access_token": data["access_token"], "refresh_token": data["refresh_token"]}


def auth_header(token: str) -> dict[str, str]:
    """Build an Authorization header dict."""
    return {"Authorization": f"Bearer {token}"}
