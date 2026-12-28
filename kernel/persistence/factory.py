import re
from collections.abc import Callable

from kernel.config import Settings

from .document import Mongo, RedisStore
from .ports import Backend, Store
from .sql import SQL

factories: dict[str, Callable[[Settings], Backend]] = {
    "postgresql": SQL,
    "mysql": SQL,
    "mongodb": Mongo,
    "redis": RedisStore,
}


def connect(settings: Settings) -> Backend:
    return factories[settings.backend](settings)


def checked(key: str) -> str:
    if not re.fullmatch(r"[a-zA-Z0-9._:-]{1,160}", key):
        raise ValueError("Invalid record key")
    return key


class PortableStore:
    def __init__(self, db: Store):
        self.db = db

    async def get(self, key: str) -> str | None:
        return await self.db.get(checked(key))

    async def put(self, key: str, value: str) -> None:
        if "\x00" in value or len(value.encode()) > 60000:
            raise ValueError("Expected text without NUL, up to 60000 UTF-8 bytes")
        await self.db.put(checked(key), value)

    async def delete(self, key: str) -> bool:
        return await self.db.delete(checked(key))
