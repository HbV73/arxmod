from __future__ import annotations

import datetime as dt

from fastapi import HTTPException, status

from kernel.security.jwt_service import decode_token_or_401, issue_access_token, issue_refresh_token
from kernel.security.passwords import hash_password, verify_password
from modules.auth.application.ports import AuthRepository


async def bootstrap_admin(
    repo: AuthRepository,
    *,
    username: str,
    password: str,
    full_name: str,
) -> dict:
    if await repo.count_users() > 0:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Bootstrap is already completed")
    user = await repo.create_user(
        username=username, full_name=full_name, password_hash=hash_password(password), is_active=True
    )
    role = await repo.get_role_by_name("admin")
    if role is None:
        role = await repo.create_role(name="admin", description="System administrator")
    p_manage_users = await repo.get_permission_by_code("auth.manage_users")
    if p_manage_users is None:
        p_manage_users = await repo.create_permission(
        code="auth.manage_users", description="Manage user lifecycle"
    )
    p_manage_roles = await repo.get_permission_by_code("auth.manage_roles")
    if p_manage_roles is None:
        p_manage_roles = await repo.create_permission(code="auth.manage_roles", description="Manage roles and permissions")
    p_admin = await repo.get_permission_by_code("auth.admin")
    if p_admin is None:
        p_admin = await repo.create_permission(code="auth.admin", description="Superuser bypass for permission checks")
    await repo.assign_role(user_id=user.id, role_id=role.id)
    await repo.grant_permission_to_role(role_id=role.id, permission_id=p_manage_users.id)
    await repo.grant_permission_to_role(role_id=role.id, permission_id=p_manage_roles.id)
    await repo.grant_permission_to_role(role_id=role.id, permission_id=p_admin.id)
    await repo.commit()
    return {"user_id": user.id, "username": user.email}


async def login(repo: AuthRepository, *, username: str, password: str) -> dict:
    user = await repo.get_user_by_username(username)
    if user is None or not verify_password(password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    if not bool(user.is_active):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User is inactive")
    roles = await repo.list_user_role_names(user.id)
    permissions = await repo.list_user_permission_codes(user.id)
    access_token, _, access_exp = issue_access_token(user_id=user.id, roles=roles, permissions=permissions)
    refresh_token, refresh_jti, refresh_exp = issue_refresh_token(user_id=user.id)
    await repo.store_refresh_token(user_id=user.id, token_jti=refresh_jti, expires_at=refresh_exp)
    await repo.commit()
    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "access_expires_at": access_exp.isoformat(),
        "refresh_expires_at": refresh_exp.isoformat(),
        "user": {
            "id": user.id,
            "username": user.email,
            "full_name": user.full_name,
            "roles": roles,
            "permissions": permissions,
        },
    }


async def refresh(repo: AuthRepository, *, refresh_token: str) -> dict:
    claims = decode_token_or_401(refresh_token, expected_type="refresh")
    jti = str(claims.get("jti") or "")
    user_id = int(claims.get("sub") or 0)
    if not jti or user_id <= 0:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")
    token_row = await repo.get_refresh_token(jti)
    if token_row is None or token_row.revoked_at is not None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token revoked")
    if token_row.expires_at <= dt.datetime.utcnow():
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token expired")
    user = await repo.get_user_by_id(user_id)
    if user is None or not bool(user.is_active):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not available")

    await repo.revoke_refresh_token(jti)
    roles = await repo.list_user_role_names(user.id)
    permissions = await repo.list_user_permission_codes(user.id)
    access_token, _, access_exp = issue_access_token(user_id=user.id, roles=roles, permissions=permissions)
    new_refresh_token, new_refresh_jti, new_refresh_exp = issue_refresh_token(user_id=user.id)
    await repo.store_refresh_token(user_id=user.id, token_jti=new_refresh_jti, expires_at=new_refresh_exp)
    await repo.commit()
    return {
        "access_token": access_token,
        "refresh_token": new_refresh_token,
        "token_type": "bearer",
        "access_expires_at": access_exp.isoformat(),
        "refresh_expires_at": new_refresh_exp.isoformat(),
    }


async def logout(repo: AuthRepository, *, refresh_token: str) -> None:
    claims = decode_token_or_401(refresh_token, expected_type="refresh")
    jti = str(claims.get("jti") or "")
    if jti:
        await repo.revoke_refresh_token(jti)
        await repo.commit()


async def create_user(repo: AuthRepository, *, username: str, password: str, full_name: str, role_ids: list[int]) -> dict:
    if await repo.get_user_by_username(username) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username already exists")
    user = await repo.create_user(
        username=username, full_name=full_name, password_hash=hash_password(password), is_active=True
    )
    for rid in sorted(set(role_ids)):
        role = await repo.get_role_by_id(rid)
        if role is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Role {rid} not found")
        await repo.assign_role(user_id=user.id, role_id=rid)
    await repo.commit()
    return {"id": user.id, "username": user.email, "full_name": user.full_name}
