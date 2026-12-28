from .dto import Record
from .ports import Repository


class Service:
    def __init__(self, repo: Repository):
        self.repo = repo

    async def read(self, key: str) -> Record | None:
        raw = await self.repo.get(key)
        return Record.model_validate_json(raw) if raw is not None else None

    async def save(self, key: str, data: Record) -> Record:
        raw = data.model_dump_json()
        if len(raw.encode()) > 60000:
            raise ValueError("Record too large")
        await self.repo.put(key, raw)
        return data

    async def remove(self, key: str) -> bool:
        return await self.repo.delete(key)
