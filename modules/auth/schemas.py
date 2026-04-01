from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from kernel.http.response import ApiResponse


class LoginIn(BaseModel):
    username: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=256)


class RefreshIn(BaseModel):
    refresh_token: str = Field(min_length=20)


class LogoutIn(BaseModel):
    refresh_token: str = Field(min_length=20)


class CreateRoleIn(BaseModel):
    name: str = Field(min_length=2, max_length=128, pattern=r"^[a-z0-9:_-]+$")
    description: str = Field(default="", max_length=500)


class CreatePermissionIn(BaseModel):
    code: str = Field(min_length=3, max_length=128, pattern=r"^[a-z0-9:_-]+$")
    description: str = Field(default="", max_length=500)


class AssignPermissionToRoleIn(BaseModel):
    permission_id: int = Field(gt=0)


class CreateUserIn(BaseModel):
    username: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=10, max_length=256)
    full_name: str = Field(min_length=2, max_length=255)
    role_ids: list[int] = Field(default_factory=list)


class AssignRoleToUserIn(BaseModel):
    role_id: int = Field(gt=0)


class GenericEnvelope(ApiResponse):
    model_config = ConfigDict(extra="forbid")
