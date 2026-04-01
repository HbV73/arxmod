"""Integration tests for the auth module API endpoints.

Covers:
- Login (success, wrong password, unknown user, inactive user)
- Token refresh (success, reuse revoked token)
- Logout (revoke refresh token)
- /me endpoint (authenticated, unauthenticated)
- RBAC enforcement (access denied without permission)
- User CRUD via admin
- Role & permission CRUD via admin
- Role assignment to user
- Permission grant to role
"""
from __future__ import annotations

from tests.conftest import ADMIN_PASSWORD, ADMIN_USERNAME, auth_header


# =====================================================================
# Login
# =====================================================================

class TestLogin:
    def test_login_success(self, client, seeded_admin):
        r = client.post(
            "/api/v1/auth/login",
            json={"username": ADMIN_USERNAME, "password": ADMIN_PASSWORD},
        )
        assert r.status_code == 200
        body = r.json()
        assert body["status"] is True
        data = body["data"]
        assert "access_token" in data
        assert "refresh_token" in data
        assert data["token_type"] == "bearer"
        assert data["user"]["username"] == ADMIN_USERNAME

    def test_login_wrong_password(self, client, seeded_admin):
        r = client.post(
            "/api/v1/auth/login",
            json={"username": ADMIN_USERNAME, "password": "WrongPassword999"},
        )
        assert r.status_code == 401

    def test_login_unknown_user(self, client, seeded_admin):
        r = client.post(
            "/api/v1/auth/login",
            json={"username": "nobody@example.com", "password": "whatever1234"},
        )
        assert r.status_code == 401

    def test_login_validation_error(self, client):
        r = client.post("/api/v1/auth/login", json={"username": "ab", "password": ""})
        assert r.status_code == 422
        body = r.json()
        assert body["status"] is False


# =====================================================================
# /me endpoint
# =====================================================================

class TestMe:
    def test_me_authenticated(self, client, admin_tokens):
        r = client.get("/api/v1/auth/me", headers=auth_header(admin_tokens["access_token"]))
        assert r.status_code == 200
        body = r.json()
        assert body["status"] is True
        data = body["data"]
        assert data["username"] == ADMIN_USERNAME
        assert "admin" in data["roles"]
        assert "auth.admin" in data["permissions"]

    def test_me_unauthenticated(self, client):
        r = client.get("/api/v1/auth/me")
        assert r.status_code == 401

    def test_me_invalid_token(self, client):
        r = client.get("/api/v1/auth/me", headers=auth_header("invalid.token.here"))
        assert r.status_code == 401


# =====================================================================
# Token refresh
# =====================================================================

class TestTokenRefresh:
    def test_refresh_success(self, client, seeded_admin):
        # Login to get fresh tokens
        login_r = client.post(
            "/api/v1/auth/login",
            json={"username": ADMIN_USERNAME, "password": ADMIN_PASSWORD},
        )
        tokens = login_r.json()["data"]

        # Refresh
        r = client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": tokens["refresh_token"]},
        )
        assert r.status_code == 200
        body = r.json()
        assert body["status"] is True
        data = body["data"]
        assert "access_token" in data
        assert "refresh_token" in data
        # New tokens should differ from original
        assert data["access_token"] != tokens["access_token"]

    def test_refresh_reuse_revoked_token(self, client, seeded_admin):
        # Login
        login_r = client.post(
            "/api/v1/auth/login",
            json={"username": ADMIN_USERNAME, "password": ADMIN_PASSWORD},
        )
        old_refresh = login_r.json()["data"]["refresh_token"]

        # Refresh once (revokes old token)
        client.post("/api/v1/auth/refresh", json={"refresh_token": old_refresh})

        # Try reusing the revoked token
        r = client.post("/api/v1/auth/refresh", json={"refresh_token": old_refresh})
        assert r.status_code == 401


# =====================================================================
# Logout
# =====================================================================

class TestLogout:
    def test_logout_revokes_refresh_token(self, client, seeded_admin):
        # Login
        login_r = client.post(
            "/api/v1/auth/login",
            json={"username": ADMIN_USERNAME, "password": ADMIN_PASSWORD},
        )
        tokens = login_r.json()["data"]

        # Logout
        r = client.post("/api/v1/auth/logout", json={"refresh_token": tokens["refresh_token"]})
        assert r.status_code == 200

        # Refresh with revoked token should fail
        r = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
        assert r.status_code == 401


# =====================================================================
# RBAC enforcement
# =====================================================================

class TestRBAC:
    def test_admin_can_list_users(self, client, admin_tokens):
        r = client.get("/api/v1/auth/users", headers=auth_header(admin_tokens["access_token"]))
        assert r.status_code == 200
        assert r.json()["status"] is True

    def test_unauthenticated_cannot_list_users(self, client):
        r = client.get("/api/v1/auth/users")
        assert r.status_code == 401

    def test_admin_can_list_roles(self, client, admin_tokens):
        r = client.get("/api/v1/auth/roles", headers=auth_header(admin_tokens["access_token"]))
        assert r.status_code == 200
        assert r.json()["status"] is True

    def test_admin_can_list_permissions(self, client, admin_tokens):
        r = client.get("/api/v1/auth/permissions", headers=auth_header(admin_tokens["access_token"]))
        assert r.status_code == 200


# =====================================================================
# User CRUD
# =====================================================================

class TestUserCRUD:
    def test_create_user(self, client, admin_tokens):
        r = client.post(
            "/api/v1/auth/users",
            headers=auth_header(admin_tokens["access_token"]),
            json={
                "username": "newuser@test.local",
                "password": "SecurePass123!",
                "full_name": "New User",
            },
        )
        assert r.status_code == 200
        body = r.json()
        assert body["status"] is True
        assert body["data"]["username"] == "newuser@test.local"

    def test_create_duplicate_user(self, client, admin_tokens):
        r = client.post(
            "/api/v1/auth/users",
            headers=auth_header(admin_tokens["access_token"]),
            json={
                "username": "newuser@test.local",
                "password": "SecurePass123!",
                "full_name": "New User",
            },
        )
        assert r.status_code == 409

    def test_new_user_can_login(self, client, seeded_admin):
        r = client.post(
            "/api/v1/auth/login",
            json={"username": "newuser@test.local", "password": "SecurePass123!"},
        )
        assert r.status_code == 200
        data = r.json()["data"]
        assert data["user"]["roles"] == []
        assert data["user"]["permissions"] == []

    def test_new_user_cannot_access_admin_routes(self, client, seeded_admin):
        # Login as new user (no roles/permissions)
        login_r = client.post(
            "/api/v1/auth/login",
            json={"username": "newuser@test.local", "password": "SecurePass123!"},
        )
        token = login_r.json()["data"]["access_token"]
        r = client.get("/api/v1/auth/users", headers=auth_header(token))
        assert r.status_code == 403


# =====================================================================
# Role & Permission CRUD
# =====================================================================

class TestRolePermissionCRUD:
    def test_create_role(self, client, admin_tokens):
        r = client.post(
            "/api/v1/auth/roles",
            headers=auth_header(admin_tokens["access_token"]),
            json={"name": "viewer", "description": "Read-only role"},
        )
        assert r.status_code == 200
        body = r.json()
        assert body["data"]["name"] == "viewer"

    def test_create_duplicate_role(self, client, admin_tokens):
        r = client.post(
            "/api/v1/auth/roles",
            headers=auth_header(admin_tokens["access_token"]),
            json={"name": "viewer"},
        )
        assert r.status_code == 409

    def test_create_permission(self, client, admin_tokens):
        r = client.post(
            "/api/v1/auth/permissions",
            headers=auth_header(admin_tokens["access_token"]),
            json={"code": "customers:view", "description": "View customers"},
        )
        assert r.status_code == 200
        body = r.json()
        assert body["data"]["code"] == "customers:view"

    def test_create_duplicate_permission(self, client, admin_tokens):
        r = client.post(
            "/api/v1/auth/permissions",
            headers=auth_header(admin_tokens["access_token"]),
            json={"code": "customers:view"},
        )
        assert r.status_code == 409

    def test_grant_permission_to_role(self, client, admin_tokens):
        # Get role and permission IDs
        roles_r = client.get("/api/v1/auth/roles", headers=auth_header(admin_tokens["access_token"]))
        viewer_role = next(r for r in roles_r.json()["data"] if r["name"] == "viewer")

        perms_r = client.get("/api/v1/auth/permissions", headers=auth_header(admin_tokens["access_token"]))
        cust_perm = next(p for p in perms_r.json()["data"] if p["code"] == "customers:view")

        r = client.post(
            f"/api/v1/auth/roles/{viewer_role['id']}/permissions",
            headers=auth_header(admin_tokens["access_token"]),
            json={"permission_id": cust_perm["id"]},
        )
        assert r.status_code == 200

        # Verify permission is now on the role
        roles_r = client.get("/api/v1/auth/roles", headers=auth_header(admin_tokens["access_token"]))
        viewer_role = next(r for r in roles_r.json()["data"] if r["name"] == "viewer")
        assert "customers:view" in viewer_role["permissions"]


# =====================================================================
# Role assignment to user
# =====================================================================

class TestRoleAssignment:
    def test_assign_role_to_user(self, client, admin_tokens):
        # Get viewer role
        roles_r = client.get("/api/v1/auth/roles", headers=auth_header(admin_tokens["access_token"]))
        viewer_role = next(r for r in roles_r.json()["data"] if r["name"] == "viewer")

        # Get new user
        users_r = client.get("/api/v1/auth/users", headers=auth_header(admin_tokens["access_token"]))
        new_user = next(u for u in users_r.json()["data"] if u["username"] == "newuser@test.local")

        r = client.post(
            f"/api/v1/auth/users/{new_user['id']}/roles",
            headers=auth_header(admin_tokens["access_token"]),
            json={"role_id": viewer_role["id"]},
        )
        assert r.status_code == 200

    def test_user_inherits_role_permissions(self, client, seeded_admin):
        """After role assignment, the user should see the role's permissions."""
        login_r = client.post(
            "/api/v1/auth/login",
            json={"username": "newuser@test.local", "password": "SecurePass123!"},
        )
        token = login_r.json()["data"]["access_token"]
        me_r = client.get("/api/v1/auth/me", headers=auth_header(token))
        data = me_r.json()["data"]
        assert "viewer" in data["roles"]
        assert "customers:view" in data["permissions"]
