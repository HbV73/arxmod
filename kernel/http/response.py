from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

# JSON `code`: integer status discriminator.
# - Success: typically 200 (or extend with app-specific numbers, e.g. 201, 10_001, …).
# - Errors: usually matches HTTP status (401, 404, 422, 500, …) for predictable client handling.

DEFAULT_OK_MESSAGE = "success"
DEFAULT_OK_CODE = 200


class ApiResponse(BaseModel):
    """Standard JSON body for all API responses (success and error)."""

    model_config = ConfigDict(extra="forbid")

    status: bool
    message: str
    data: Any | None = None
    code: int = Field(..., ge=0, description="Numeric response / business code")


def api_ok(
    data: Any = None,
    *,
    message: str = DEFAULT_OK_MESSAGE,
    code: int = DEFAULT_OK_CODE,
) -> dict[str, Any]:
    return {
        "status": True,
        "message": message,
        "data": data,
        "code": code,
    }
