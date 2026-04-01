"""Contracts that domain modules must implement for kernel security."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(slots=True)
class AuthenticatedUser:
    """Minimal user info needed by the security layer."""

    id: int
    email: str
    is_active: bool


class AuthUserLookup(Protocol):
    """Interface the auth module must satisfy so kernel can resolve principals."""

    async def get_user_by_id(self, user_id: int) -> AuthenticatedUser | None: ...

    async def list_user_role_names(self, user_id: int) -> list[str]: ...

    async def list_user_permission_codes(self, user_id: int) -> list[str]: ...
