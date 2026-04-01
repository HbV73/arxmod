from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class Principal:
    user_id: int
    email: str
    roles: list[str]
    permissions: list[str]

    def has_permission(self, code: str) -> bool:
        return "auth.admin" in self.permissions or code in self.permissions
