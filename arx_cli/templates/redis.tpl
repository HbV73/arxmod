from kernel.persistence.document import RedisStore


class Adapter:
    def __init__(self, db: RedisStore):
        self.client = db.client

    async def get(self, key: str) -> str | None:
        return await self.client.get("arxmod:mod:$name:" + key)

    async def put(self, key: str, value: str) -> None:
        await self.client.set("arxmod:mod:$name:" + key, value)

    async def delete(self, key: str) -> bool:
        return bool(await self.client.delete("arxmod:mod:$name:" + key))
