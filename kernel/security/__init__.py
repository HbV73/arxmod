from dataclasses import dataclass
from typing import Annotated, Protocol

from fastapi import Depends, HTTPException, Request


@dataclass(frozen=True, slots=True)
class Principal:
    subject: str
    permissions: frozenset[str] = frozenset()

    tenant: str | None = None
    roles: frozenset[str] = frozenset()


class Authenticator(Protocol):
    async def __call__(self, request: Request) -> Principal | None: ...


async def require_principal(request: Request) -> Principal:
    provider: Authenticator | None = getattr(request.app.state, "authenticate", None)
    user = await provider(request) if provider else None
    if user is None:
        raise HTTPException(401, "Authentication required", headers={"WWW-Authenticate": "Bearer"})
    request.state.principal = user
    return user


def require_permission(code: str):
    async def check(user: Annotated[Principal, Depends(require_principal)]) -> Principal:
        if code not in user.permissions:
            raise HTTPException(403, "Forbidden")
        return user

    return check
