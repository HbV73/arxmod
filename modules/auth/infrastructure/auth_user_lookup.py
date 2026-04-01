"""Adapter that satisfies kernel.security.ports.AuthUserLookup using SQLAlchemy."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession

from kernel.security.ports import AuthenticatedUser
from modules.auth.infrastructure.models import Permission, Role, RolePermission, User, UserRole


class SqlAlchemyAuthUserLookup:
    """Implements the AuthUserLookup protocol expected by kernel/security."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def get_user_by_id(self, user_id: int) -> AuthenticatedUser | None:
        async with self._session_factory() as db:
            row = await db.scalar(select(User).where(User.id == user_id))
            if row is None:
                return None
            return AuthenticatedUser(
                id=row.id,
                email=row.email,
                is_active=bool(row.is_active),
            )

    async def list_user_role_names(self, user_id: int) -> list[str]:
        async with self._session_factory() as db:
            q = (
                select(Role.name)
                .join(UserRole, UserRole.role_id == Role.id)
                .where(UserRole.user_id == user_id)
                .order_by(Role.name)
            )
            return [x for x in (await db.scalars(q)).all()]

    async def list_user_permission_codes(self, user_id: int) -> list[str]:
        async with self._session_factory() as db:
            q = (
                select(Permission.code)
                .join(RolePermission, RolePermission.permission_id == Permission.id)
                .join(UserRole, UserRole.role_id == RolePermission.role_id)
                .where(UserRole.user_id == user_id)
                .order_by(Permission.code)
            )
            return list(dict.fromkeys((await db.scalars(q)).all()))
