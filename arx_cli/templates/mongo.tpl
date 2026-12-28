from kernel.persistence.document import Mongo


class Adapter:
    def __init__(self, db: Mongo):
        self.collection = db.client.get_default_database()["mod_$name"]

    async def get(self, key: str) -> str | None:
        doc = await self.collection.find_one({"_id": key})
        return doc["payload"] if doc else None

    async def put(self, key: str, value: str) -> None:
        await self.collection.update_one({"_id": key}, {"$$set": {"payload": value}}, upsert=True)

    async def delete(self, key: str) -> bool:
        return (await self.collection.delete_one({"_id": key})).deleted_count == 1
