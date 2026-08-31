"""In-process priority queue. Never blocks ingest; drop P3–P4 under load or budget."""

from __future__ import annotations

import asyncio
import itertools
import time
from dataclasses import dataclass, field
from typing import Any

from app.ai.tasks import P3, TASKS


@dataclass(order=True)
class AiJob:
    priority: int
    seq: int
    task: str = field(compare=False)
    symbol: str = field(compare=False, default="")
    payload: dict[str, Any] = field(compare=False, default_factory=dict)
    enqueued_at: float = field(compare=False, default_factory=time.time)
    id: str = field(compare=False, default="")


class AiQueue:
    def __init__(self, maxsize: int = 200) -> None:
        self._q: asyncio.PriorityQueue[AiJob] = asyncio.PriorityQueue(maxsize=maxsize)
        self._seq = itertools.count()
        self.dropped = 0
        self.enqueued = 0

    @property
    def depth(self) -> int:
        return self._q.qsize()

    def put_nowait(self, task: str, *, symbol: str = "", payload: dict[str, Any] | None = None, priority: int | None = None) -> AiJob | None:
        spec = TASKS.get(task)
        if not spec:
            return None
        pr = spec.priority if priority is None else priority
        depth = self.depth
        if pr >= P3 and depth >= 40:
            self.dropped += 1
            return None
        job = AiJob(
            priority=pr,
            seq=next(self._seq),
            task=task,
            symbol=symbol or str((payload or {}).get("symbol") or ""),
            payload=payload or {},
            id=f"job_{int(time.time() * 1000)}_{next(self._seq)}",
        )
        try:
            self._q.put_nowait(job)
        except asyncio.QueueFull:
            self.dropped += 1
            return None
        self.enqueued += 1
        return job

    async def get(self) -> AiJob:
        return await self._q.get()

    def task_done(self) -> None:
        self._q.task_done()
