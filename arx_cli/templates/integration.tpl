from collections.abc import Awaitable, Callable


class ClientAdapter:
    """Supply the transport in the composition root."""

    def __init__(self, send: Callable[[str], Awaitable[str]]):
        self.send = send

    async def exchange(self, message: str) -> str:
        return await self.send(message)
