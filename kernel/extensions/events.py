from collections.abc import Awaitable, Callable
from typing import Any

Handler = Callable[[dict[str, Any]], Awaitable[None]]


class EventBus:
    def __init__(self):
        self.listeners: dict[str, list[Handler]] = {}

    def subscribe(self, topic: str, handler: Handler) -> None:
        group = self.listeners.setdefault(topic, [])
        if handler in group:
            raise ValueError("Duplicate listener")
        group.append(handler)

    async def publish(self, topic: str, payload: dict[str, Any]) -> None:
        for handler in tuple(self.listeners.get(topic, ())):
            await handler(payload)
