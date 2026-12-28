from kernel.persistence.ports import Store


class Adapter:
    def __init__(self, store: Store):
        self.store = store

    async def get(self, key: str) -> str | None:
        return await self.store.get("$name:" + key)

    async def put(self, key: str, value: str) -> None:
        await self.store.put("$name:" + key, value)

    async def delete(self, key: str) -> bool:
        return await self.store.delete("$name:" + key)
