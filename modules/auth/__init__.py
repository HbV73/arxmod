from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from fastapi import FastAPI


def register(app: FastAPI) -> None:
    """Register auth services on app.state for kernel security layer."""
    from modules.auth.infrastructure.auth_user_lookup import SqlAlchemyAuthUserLookup

    app.state.auth_user_lookup = SqlAlchemyAuthUserLookup(app.state.session_factory)


__all__ = ["register"]
