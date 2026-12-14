"""Per-process notification queues; optional Redis carries only invalidation signals."""
from __future__ import annotations

import asyncio


class EventBroker:
    def __init__(self, queue_size: int = 8):
        self._subscribers: set[asyncio.Queue[dict[str, str]]] = set()
        self._queue_size = queue_size
        self._lock = asyncio.Lock()

    async def subscribe(self) -> asyncio.Queue[dict[str, str]]:
        queue: asyncio.Queue[dict[str, str]] = asyncio.Queue(maxsize=self._queue_size)
        async with self._lock:
            self._subscribers.add(queue)
        return queue

    async def unsubscribe(self, queue: asyncio.Queue[dict[str, str]]) -> None:
        async with self._lock:
            self._subscribers.discard(queue)

    async def publish(self, event: dict[str, str] | None = None) -> None:
        # Network records are fetched by an authenticated consumer; the bus carries no device/DNS data.
        event = event or {"kind": "snapshot_invalidated"}
        async with self._lock:
            subscribers = tuple(self._subscribers)
        for queue in subscribers:
            if queue.full():
                try:
                    queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                continue
