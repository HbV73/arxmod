from typing import Any

from pymongo import AsyncMongoClient
from redis.asyncio import Redis

from kernel.config import Settings


class Mongo:
    def __init__(self, s: Settings):
        self.client: AsyncMongoClient[dict[str, Any]] = AsyncMongoClient(
            s.database_url.get_secret_value(),
            serverSelectionTimeoutMS=int(s.db_timeout * 1000),
            timeoutMS=int(s.db_timeout * 1000),
            maxPoolSize=s.db_pool_size,
        )
        self.records = self.client.get_default_database()["arxmod_records"]
        if not self.records.write_concern.acknowledged:
            raise ValueError("Acknowledged Mongo writes required")

    async def ping(self) -> None:
        await self.client.get_default_database().command("ping")

    async def put(self, key: str, value: str) -> None:
        await self.records.update_one({"_id": key}, {"$set": {"payload": value}}, upsert=True)

    async def get(self, key: str) -> str | None:
        row = await self.records.find_one({"_id": key})
        return row["payload"] if row else None

    async def delete(self, key: str) -> bool:
        return (await self.records.delete_one({"_id": key})).deleted_count == 1

    async def close(self) -> None:
        await self.client.close()


class RedisStore:
    def __init__(self, s: Settings):
        self.client = Redis.from_url(
            s.database_url.get_secret_value(),
            decode_responses=True,
            socket_connect_timeout=s.db_timeout,
            socket_timeout=s.db_timeout,
            max_connections=s.db_pool_size,
        )

    async def ping(self) -> None:
        await self.client.execute_command("PING")

    async def put(self, key: str, value: str) -> None:
        await self.client.set("arxmod:" + key, value)

    async def get(self, key: str) -> str | None:
        return await self.client.get("arxmod:" + key)

    async def delete(self, key: str) -> bool:
        return bool(await self.client.delete("arxmod:" + key))

    async def close(self) -> None:
        await self.client.aclose()
