"""Run timeline: events are persisted, then fanned out to live subscribers (SSE)."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from typing import Any

from app.store.db import Database


class EventBus:
    def __init__(self, db: Database) -> None:
        self.db = db
        self._subscribers: dict[str, set[asyncio.Queue]] = defaultdict(set)

    async def emit(self, run_id: str, type: str, agent: str, message: str, data: dict[str, Any] | None = None) -> None:
        ev = await self.db.add_event(run_id, type, agent, message, data)
        payload = ev.to_dict()
        for q in list(self._subscribers.get(run_id, ())):
            try:
                q.put_nowait(payload)
            except asyncio.QueueFull:  # slow consumer: drop, it can resync via ?after=
                pass

    def subscribe(self, run_id: str) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=1000)
        self._subscribers[run_id].add(q)
        return q

    def unsubscribe(self, run_id: str, q: asyncio.Queue) -> None:
        self._subscribers[run_id].discard(q)
        if not self._subscribers[run_id]:
            self._subscribers.pop(run_id, None)
