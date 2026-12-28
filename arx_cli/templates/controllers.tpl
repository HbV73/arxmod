from fastapi import HTTPException

from ..application.service import Service
from .schemas import Record


class Controller:
    def __init__(self, service: Service):
        self.service = service

    async def read(self, key: str) -> Record:
        row = await self.service.read(key)
        if row is None:
            raise HTTPException(404, "Not found")
        return row

    async def save(self, key: str, body: Record) -> Record:
        try:
            return await self.service.save(key, body)
        except ValueError as exc:
            raise HTTPException(422, "Invalid record") from exc

    async def remove(self, key: str) -> bool:
        if not await self.service.remove(key):
            raise HTTPException(404, "Not found")
        return True
