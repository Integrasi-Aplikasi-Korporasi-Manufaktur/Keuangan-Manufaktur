"""Registry subscriber in-memory untuk SSE; publish aman dari thread sinkron mana pun."""

from __future__ import annotations

import asyncio
import threading

_subscribers: list[tuple[asyncio.AbstractEventLoop, asyncio.Queue]] = []
_lock = threading.Lock()


def subscribe() -> asyncio.Queue:
    queue: asyncio.Queue = asyncio.Queue(maxsize=100)
    with _lock:
        _subscribers.append((asyncio.get_running_loop(), queue))
    return queue


def unsubscribe(queue: asyncio.Queue) -> None:
    with _lock:
        _subscribers[:] = [entry for entry in _subscribers if entry[1] is not queue]


def publish(event: str, data: dict | None = None) -> None:
    payload = {"event": event, **(data or {})}
    with _lock:
        subscribers = list(_subscribers)

    def deliver(queue: asyncio.Queue) -> None:
        try:
            queue.put_nowait(payload)
        except asyncio.QueueFull:
            pass  # subscriber lambat: drop, jangan blokir publisher

    for loop, queue in subscribers:
        try:
            loop.call_soon_threadsafe(deliver, queue)
        except RuntimeError:
            pass  # loop sudah ditutup
