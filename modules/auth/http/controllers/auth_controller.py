from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from kernel.http.response import api_ok
from kernel.security.principal import Principal
from modules.auth.application.service import create_user, login, logout, refresh
from modules.auth.infrastructure.repository import SqlAlchemyAuthRepository
from modules.auth.schemas import (
    AssignPermissionToRoleIn,
    AssignRoleToUserIn,
    CreatePermissionIn,
    CreateRoleIn,
    CreateUserIn,
    GenericEnvelope,
    LoginIn,
    LogoutIn,
    RefreshIn,
)


class AuthController:
    """HTTP layer — maps requests to application services (Laravel-style controller)."""

    def __init__(self, db: AsyncSession) -> None:
        self._db = db
        self._repo = SqlAlchemyAuthRepository(db)

    async def login(self, payload: LoginIn) -> GenericEnvelope:
        result = await login(self._repo, username=payload.username, password=payload.password)
        return GenericEnvelope(**api_ok(result, message="Login successful"))

    async def refresh(self, payload: RefreshIn) -> GenericEnvelope:
        result = await refresh(self._repo, refresh_token=payload.refresh_token)
        return GenericEnvelope(**api_ok(result, message="Token refreshed"))

    async def logout(self, payload: LogoutIn) -> GenericEnvelope:
        await logout(self._repo, refresh_token=payload.refresh_token)
        return GenericEnvelope(**api_ok(None, message="Logout successful"))

    async def me(self, principal: Principal) -> GenericEnvelope:
        user = await self._repo.get_user_by_id(principal.user_id)
        if user is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
        data = {
            "id": user.id,
            "username": user.email,
            "full_name": user.full_name,
            "is_active": bool(user.is_active),
            "roles": await self._repo.list_user_role_names(user.id),
            "permissions": await self._repo.list_user_permission_codes(user.id),
        }
        return GenericEnvelope(**api_ok(data))

    async def list_users(self) -> GenericEnvelope:
        rows = []
        for user in await self._repo.list_users():
            rows.append(
                {
                    "id": user.id,
                    "username": user.email,
                    "full_name": user.full_name,
                    "is_active": bool(user.is_active),
                    "roles": await self._repo.list_user_role_names(user.id),
                    "permissions": await self._repo.list_user_permission_codes(user.id),
                }
            )
        return GenericEnvelope(**api_ok(rows))

    async def create_user(self, payload: CreateUserIn) -> GenericEnvelope:
        result = await create_user(
            self._repo,
            username=payload.username,
            password=payload.password,
            full_name=payload.full_name,
            role_ids=payload.role_ids,
        )
        return GenericEnvelope(**api_ok(result, message="User created"))

    async def assign_role_to_user(self, user_id: int, payload: AssignRoleToUserIn) -> GenericEnvelope:
        user = await self._repo.get_user_by_id(user_id)
        role = await self._repo.get_role_by_id(payload.role_id)
        if user is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
        if role is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Role not found")
        await self._repo.assign_role(user_id=user_id, role_id=payload.role_id)
        await self._repo.commit()
        return GenericEnvelope(**api_ok({"user_id": user_id, "role_id": payload.role_id}, message="Role assigned"))

    async def list_roles(self) -> GenericEnvelope:
        rows = [
            {
                "id": role.id,
                "name": role.name,
                "description": role.description,
                "permissions": await self._repo.list_role_permission_codes(role.id),
            }
            for role in await self._repo.list_roles()
        ]
        return GenericEnvelope(**api_ok(rows))

    async def create_role(self, payload: CreateRoleIn) -> GenericEnvelope:
        if await self._repo.get_role_by_name(payload.name) is not None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Role already exists")
        role = await self._repo.create_role(name=payload.name, description=payload.description)
        await self._repo.commit()
        return GenericEnvelope(
            **api_ok(
                {"id": role.id, "name": role.name, "description": role.description},
                message="Role created",
            )
        )

    async def list_permissions(self) -> GenericEnvelope:
        rows = [{"id": p.id, "code": p.code, "description": p.description} for p in await self._repo.list_permissions()]
        return GenericEnvelope(**api_ok(rows))

    async def create_permission(self, payload: CreatePermissionIn) -> GenericEnvelope:
        if await self._repo.get_permission_by_code(payload.code) is not None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Permission already exists")
        p = await self._repo.create_permission(code=payload.code, description=payload.description)
        await self._repo.commit()
        return GenericEnvelope(**api_ok({"id": p.id, "code": p.code, "description": p.description}, message="Created"))

    async def assign_permission_to_role(self, role_id: int, payload: AssignPermissionToRoleIn) -> GenericEnvelope:
        role = await self._repo.get_role_by_id(role_id)
        perm = await self._repo.get_permission_by_id(payload.permission_id)
        if role is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Role not found")
        if perm is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Permission not found")
        await self._repo.grant_permission_to_role(role_id=role_id, permission_id=payload.permission_id)
        await self._repo.commit()
        return GenericEnvelope(
            **api_ok({"role_id": role_id, "permission_id": payload.permission_id}, message="Granted")
        )
