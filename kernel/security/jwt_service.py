from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

import jwt
from fastapi import HTTPException, status

from kernel.config import get_settings


def issue_access_token(*, user_id: int, roles: list[str], permissions: list[str]) -> tuple[str, str, dt.datetime]:
    settings = get_settings()
    now = dt.datetime.now(dt.timezone.utc)
    exp = now + dt.timedelta(minutes=int(settings.access_token_ttl_minutes))
    jti = str(uuid.uuid4())
    payload = {
        "sub": str(user_id),
        "typ": "access",
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "roles": roles,
        "permissions": permissions,
    }
    token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return token, jti, exp


def issue_refresh_token(*, user_id: int) -> tuple[str, str, dt.datetime]:
    settings = get_settings()
    now = dt.datetime.now(dt.timezone.utc)
    exp = now + dt.timedelta(days=int(settings.refresh_token_ttl_days))
    jti = str(uuid.uuid4())
    payload = {
        "sub": str(user_id),
        "typ": "refresh",
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return token, jti, exp


def decode_token_or_401(token: str, *, expected_type: str | None = None) -> dict[str, Any]:
    settings = get_settings()
    try:
        claims = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
    except jwt.InvalidTokenError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token") from exc
    typ = str(claims.get("typ") or "")
    if expected_type and typ != expected_type:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token type")
    return claims
