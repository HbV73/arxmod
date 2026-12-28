from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, Path
from pydantic import BaseModel

from kernel.http.response import ApiResponse

from .controllers import Controller
from .deps import controller
from .schemas import Record

router = APIRouter(prefix="/$name", tags=["$name"])
Key = Annotated[str, Path(pattern=r"^[a-zA-Z0-9._-]{1,96}$$")]
Handler = Annotated[Controller, Depends(controller)]


class Created(BaseModel):
    key: str
    record: Record


@router.post("", status_code=201)
async def create(body: Record, ctrl: Handler) -> ApiResponse[Created]:
    key = uuid4().hex
    saved = await ctrl.save(key, body)
    return ApiResponse[Created](data=Created(key=key, record=saved), code=201)


@router.get("/{key}")
async def read(key: Key, ctrl: Handler) -> ApiResponse[Record]:
    return ApiResponse[Record](data=await ctrl.read(key))


@router.put("/{key}")
async def upsert(key: Key, body: Record, ctrl: Handler) -> ApiResponse[Record]:
    return ApiResponse[Record](data=await ctrl.save(key, body))


@router.delete("/{key}")
async def remove(key: Key, ctrl: Handler) -> ApiResponse[bool]:
    return ApiResponse[bool](data=await ctrl.remove(key))
