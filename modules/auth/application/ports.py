from __future__ import annotations

from abc import ABC, abstractmethod

from modules.auth.infrastructure.models import Permission, RefreshToken, Role, User


class AuthRepository(ABC):
    @abstractmethod
    async def count_users(self) -> int:
        ...

    @abstractmethod
    async def get_user_by_username(self, username: str) -> User | None:
        ...

    @abstractmethod
    async def get_user_by_id(self, user_id: int) -> User | None:
        ...

    @abstractmethod
    async def create_user(self, *, username: str, full_name: str, password_hash: str, is_active: bool = True) -> User:
        ...

    @abstractmethod
    async def list_users(self) -> list[User]:
        ...

    @abstractmethod
    async def create_role(self, *, name: str, description: str = "") -> Role:
        ...

    @abstractmethod
    async def get_role_by_name(self, name: str) -> Role | None:
        ...

    @abstractmethod
    async def get_role_by_id(self, role_id: int) -> Role | None:
        ...

    @abstractmethod
    async def list_roles(self) -> list[Role]:
        ...

    @abstractmethod
    async def assign_role(self, *, user_id: int, role_id: int) -> None:
        ...

    @abstractmethod
    async def create_permission(self, *, code: str, description: str = "") -> Permission:
        ...

    @abstractmethod
    async def get_permission_by_code(self, code: str) -> Permission | None:
        ...

    @abstractmethod
    async def get_permission_by_id(self, permission_id: int) -> Permission | None:
        ...

    @abstractmethod
    async def list_permissions(self) -> list[Permission]:
        ...

    @abstractmethod
    async def grant_permission_to_role(self, *, role_id: int, permission_id: int) -> None:
        ...

    @abstractmethod
    async def list_user_role_names(self, user_id: int) -> list[str]:
        ...

    @abstractmethod
    async def list_user_permission_codes(self, user_id: int) -> list[str]:
        ...

    @abstractmethod
    async def list_role_permission_codes(self, role_id: int) -> list[str]:
        ...

    @abstractmethod
    async def store_refresh_token(self, *, user_id: int, token_jti: str, expires_at) -> RefreshToken:
        ...

    @abstractmethod
    async def get_refresh_token(self, token_jti: str) -> RefreshToken | None:
        ...

    @abstractmethod
    async def revoke_refresh_token(self, token_jti: str) -> None:
        ...

    @abstractmethod
    async def commit(self) -> None:
        ...
