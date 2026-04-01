from __future__ import annotations

import datetime as dt

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from modules.auth.application.ports import AuthRepository
from modules.auth.infrastructure.models import Permission, RefreshToken, Role, RolePermission, User, UserRole


class SqlAlchemyAuthRepository(AuthRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def count_users(self) -> int:
        return len((await self._session.scalars(select(User.id))).all())

    async def get_user_by_username(self, username: str) -> User | None:
        # Persisted column is still `email` for backward DB compatibility, but API contract uses `username`.
        return await self._session.scalar(select(User).where(User.email == username.strip().lower()))

    async def get_user_by_id(self, user_id: int) -> User | None:
        return await self._session.scalar(select(User).where(User.id == user_id))

    async def create_user(self, *, username: str, full_name: str, password_hash: str, is_active: bool = True) -> User:
        row = User(
            email=username.strip().lower(),
            full_name=full_name.strip(),
            password_hash=password_hash,
            is_active=1 if is_active else 0,
        )
        self._session.add(row)
        await self._session.flush()
        return row

    async def list_users(self) -> list[User]:
        return (await self._session.scalars(select(User).order_by(User.id))).all()

    async def create_role(self, *, name: str, description: str = "") -> Role:
        row = Role(name=name.strip().lower(), description=description.strip())
        self._session.add(row)
        await self._session.flush()
        return row

    async def get_role_by_name(self, name: str) -> Role | None:
        return await self._session.scalar(select(Role).where(Role.name == name.strip().lower()))

    async def get_role_by_id(self, role_id: int) -> Role | None:
        return await self._session.scalar(select(Role).where(Role.id == role_id))

    async def list_roles(self) -> list[Role]:
        return (await self._session.scalars(select(Role).order_by(Role.name))).all()

    async def assign_role(self, *, user_id: int, role_id: int) -> None:
        exists = await self._session.scalar(
            select(UserRole).where(and_(UserRole.user_id == user_id, UserRole.role_id == role_id))
        )
        if exists is None:
            self._session.add(UserRole(user_id=user_id, role_id=role_id))

    async def create_permission(self, *, code: str, description: str = "") -> Permission:
        row = Permission(code=code.strip().lower(), description=description.strip())
        self._session.add(row)
        await self._session.flush()
        return row

    async def get_permission_by_code(self, code: str) -> Permission | None:
        return await self._session.scalar(select(Permission).where(Permission.code == code.strip().lower()))

    async def get_permission_by_id(self, permission_id: int) -> Permission | None:
        return await self._session.scalar(select(Permission).where(Permission.id == permission_id))

    async def list_permissions(self) -> list[Permission]:
        return (await self._session.scalars(select(Permission).order_by(Permission.code))).all()

    async def grant_permission_to_role(self, *, role_id: int, permission_id: int) -> None:
        exists = await self._session.scalar(
            select(RolePermission).where(
                and_(RolePermission.role_id == role_id, RolePermission.permission_id == permission_id)
            )
        )
        if exists is None:
            self._session.add(RolePermission(role_id=role_id, permission_id=permission_id))

    async def list_user_role_names(self, user_id: int) -> list[str]:
        q = (
            select(Role.name)
            .join(UserRole, UserRole.role_id == Role.id)
            .where(UserRole.user_id == user_id)
            .order_by(Role.name)
        )
        return [x for x in (await self._session.scalars(q)).all()]

    async def list_user_permission_codes(self, user_id: int) -> list[str]:
        q = (
            select(Permission.code)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .join(UserRole, UserRole.role_id == RolePermission.role_id)
            .where(UserRole.user_id == user_id)
            .order_by(Permission.code)
        )
        return list(dict.fromkeys((await self._session.scalars(q)).all()))

    async def list_role_permission_codes(self, role_id: int) -> list[str]:
        q = (
            select(Permission.code)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .where(RolePermission.role_id == role_id)
            .order_by(Permission.code)
        )
        return [x for x in (await self._session.scalars(q)).all()]

    async def store_refresh_token(self, *, user_id: int, token_jti: str, expires_at: dt.datetime) -> RefreshToken:
        row = RefreshToken(user_id=user_id, token_jti=token_jti, expires_at=expires_at.replace(tzinfo=None))
        self._session.add(row)
        await self._session.flush()
        return row

    async def get_refresh_token(self, token_jti: str) -> RefreshToken | None:
        return await self._session.scalar(select(RefreshToken).where(RefreshToken.token_jti == token_jti))

    async def revoke_refresh_token(self, token_jti: str) -> None:
        row = await self.get_refresh_token(token_jti)
        if row is not None and row.revoked_at is None:
            row.revoked_at = dt.datetime.utcnow()

    async def commit(self) -> None:
        await self._session.commit()
