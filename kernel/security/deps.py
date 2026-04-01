from __future__ import annotations

from collections.abc import Callable

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from kernel.security.jwt_service import decode_token_or_401
from kernel.security.ports import AuthUserLookup
from kernel.security.principal import Principal

_bearer = HTTPBearer(auto_error=False)


def _get_user_lookup(request: Request) -> AuthUserLookup:
    """Retrieve the AuthUserLookup registered on app.state by the auth module."""
    lookup: AuthUserLookup | None = getattr(request.app.state, "auth_user_lookup", None)
    if lookup is None:
        raise RuntimeError(
            "auth_user_lookup not registered on app.state. "
            "The auth module must set app.state.auth_user_lookup during lifespan."
        )
    return lookup


async def require_principal(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> Principal:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    claims = decode_token_or_401(credentials.credentials, expected_type="access")
    user_id = int(claims.get("sub") or 0)
    if user_id <= 0:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token subject")

    lookup = _get_user_lookup(request)
    user = await lookup.get_user_by_id(user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User is inactive")
    roles = await lookup.list_user_role_names(user.id)
    permissions = await lookup.list_user_permission_codes(user.id)
    return Principal(
        user_id=user.id,
        email=user.email,
        roles=roles,
        permissions=permissions,
    )


def require_permission(code: str) -> Callable[[Principal], Principal]:
    def _dep(principal: Principal = Depends(require_principal)) -> Principal:
        if not principal.has_permission(code):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")
        return principal

    return _dep
