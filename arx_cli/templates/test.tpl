from unittest.mock import AsyncMock

from ..application.dto import Record
from ..application.service import Service


async def test_roundtrip():
    repo = AsyncMock()
    service = Service(repo)
    item = Record.model_validate($sample)
    await service.save("key", item)
    repo.get.return_value = item.model_dump_json()
    assert await service.read("key") == item
    repo.put.assert_awaited_once_with("key", item.model_dump_json())
    repo.delete.return_value = True
    assert await service.remove("key")
