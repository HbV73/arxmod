from __future__ import annotations

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from kernel.http.deps import get_db
from modules.auth.http.controllers.auth_controller import AuthController


def get_auth_controller(db: AsyncSession = Depends(get_db)) -> AuthController:
    return AuthController(db)
