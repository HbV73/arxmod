from __future__ import annotations

from fastapi import APIRouter, Depends

from kernel.security.deps import require_permission, require_principal
from kernel.security.principal import Principal
from modules.auth.http.controllers.auth_controller import AuthController
from modules.auth.http.deps import get_auth_controller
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

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=GenericEnvelope)
async def login_route(
    payload: LoginIn,
    ctrl: AuthController = Depends(get_auth_controller),
) -> GenericEnvelope:
    return await ctrl.login(payload)


@router.post("/refresh", response_model=GenericEnvelope)
async def refresh_route(
    payload: RefreshIn,
    ctrl: AuthController = Depends(get_auth_controller),
) -> GenericEnvelope:
    return await ctrl.refresh(payload)


@router.post("/logout", response_model=GenericEnvelope)
async def logout_route(
    payload: LogoutIn,
    ctrl: AuthController = Depends(get_auth_controller),
) -> GenericEnvelope:
    return await ctrl.logout(payload)


@router.get("/me", response_model=GenericEnvelope)
async def me_route(
    principal: Principal = Depends(require_principal),
    ctrl: AuthController = Depends(get_auth_controller),
) -> GenericEnvelope:
    return await ctrl.me(principal)


@router.get("/users", response_model=GenericEnvelope)
async def list_users_route(
    _: Principal = Depends(require_permission("auth.manage_users")),
    ctrl: AuthController = Depends(get_auth_controller),
) -> GenericEnvelope:
    return await ctrl.list_users()


@router.post("/users", response_model=GenericEnvelope)
async def create_user_route(
    payload: CreateUserIn,
    _: Principal = Depends(require_permission("auth.manage_users")),
    ctrl: AuthController = Depends(get_auth_controller),
) -> GenericEnvelope:
    return await ctrl.create_user(payload)


@router.post("/users/{user_id}/roles", response_model=GenericEnvelope)
async def assign_role_to_user_route(
    user_id: int,
    payload: AssignRoleToUserIn,
    _: Principal = Depends(require_permission("auth.manage_users")),
    ctrl: AuthController = Depends(get_auth_controller),
) -> GenericEnvelope:
    return await ctrl.assign_role_to_user(user_id, payload)


@router.get("/roles", response_model=GenericEnvelope)
async def list_roles_route(
    _: Principal = Depends(require_permission("auth.manage_roles")),
    ctrl: AuthController = Depends(get_auth_controller),
) -> GenericEnvelope:
    return await ctrl.list_roles()


@router.post("/roles", response_model=GenericEnvelope)
async def create_role_route(
    payload: CreateRoleIn,
    _: Principal = Depends(require_permission("auth.manage_roles")),
    ctrl: AuthController = Depends(get_auth_controller),
) -> GenericEnvelope:
    return await ctrl.create_role(payload)


@router.get("/permissions", response_model=GenericEnvelope)
async def list_permissions_route(
    _: Principal = Depends(require_permission("auth.manage_roles")),
    ctrl: AuthController = Depends(get_auth_controller),
) -> GenericEnvelope:
    return await ctrl.list_permissions()


@router.post("/permissions", response_model=GenericEnvelope)
async def create_permission_route(
    payload: CreatePermissionIn,
    _: Principal = Depends(require_permission("auth.manage_roles")),
    ctrl: AuthController = Depends(get_auth_controller),
) -> GenericEnvelope:
    return await ctrl.create_permission(payload)


@router.post("/roles/{role_id}/permissions", response_model=GenericEnvelope)
async def assign_permission_to_role_route(
    role_id: int,
    payload: AssignPermissionToRoleIn,
    _: Principal = Depends(require_permission("auth.manage_roles")),
    ctrl: AuthController = Depends(get_auth_controller),
) -> GenericEnvelope:
    return await ctrl.assign_permission_to_role(role_id, payload)
