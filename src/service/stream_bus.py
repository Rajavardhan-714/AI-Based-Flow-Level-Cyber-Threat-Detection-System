"""
In-Process Async Telemetry Broadcaster (Phase 24 — STREAM-UI-01)

Provides non-blocking pub/sub from /predict and /stream inference paths to
connected WebSocket /stream?mode=push subscribers with bounded queues.
"""

from __future__ import annotations

import asyncio
import uuid
from typing import Any


class StreamBroadcaster:
    """Bounded per-subscriber async queue broadcaster for scored flow batches."""

    def __init__(self, max_queue_size: int = 128) -> None:
        self._max_queue_size = max(1, int(max_queue_size))
        self._subscribers: set[asyncio.Queue[dict[str, Any]]] = set()

    def subscribe(self) -> asyncio.Queue[dict[str, Any]]:
        """Register a new subscriber queue."""
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=self._max_queue_size)
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[dict[str, Any]]) -> None:
        """Remove a subscriber queue on disconnect."""
        self._subscribers.discard(queue)

    def publish_batch(
        self,
        flows: list[dict[str, Any]],
        *,
        correlation_id: str | None = None,
    ) -> str:
        """
        Publish a scored flow batch to all active subscribers without blocking.

        Drops the oldest queued frame if a subscriber queue is full.
        """
        corr_id = correlation_id or uuid.uuid4().hex[:12]
        if not self._subscribers or not flows:
            return corr_id

        event: dict[str, Any] = {
            "type": "flow_batch",
            "correlation_id": corr_id,
            "flows": flows,
        }
        for queue in list(self._subscribers):
            if queue.full():
                try:
                    queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                pass
        return corr_id
