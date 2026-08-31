"""Daily USD cap and per-minute rate limit. Low-priority work is dropped first."""

from __future__ import annotations

import time
from collections import deque
from datetime import datetime, timezone


# USD per 1M tokens (input, output). Unknown models use the mini pair.
PRICE = {
    "openai/gpt-4o-mini": (0.15, 0.60),
    "openai/gpt-4o": (2.50, 10.00),
    "anthropic/claude-sonnet-4": (3.00, 15.00),
    "google/gemini-2.5-flash": (0.15, 0.60),
}


def estimate_cost(model: str, tokens_in: int, tokens_out: int) -> float:
    inn, out = PRICE.get(model, (0.15, 0.60))
    return (tokens_in / 1_000_000.0) * inn + (tokens_out / 1_000_000.0) * out


class Budget:
    def __init__(self, max_usd: float, rpm: int) -> None:
        self.max_usd = max_usd
        self.rpm = rpm
        self.day = ""
        self.spend = 0.0
        self.hits: deque[float] = deque()

    def _roll(self) -> None:
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        if today != self.day:
            self.day = today
            self.spend = 0.0
            self.hits.clear()
        now = time.time()
        while self.hits and now - self.hits[0] > 60:
            self.hits.popleft()

    def allow(self, *, critical: bool = False) -> bool:
        self._roll()
        if len(self.hits) >= self.rpm:
            return False
        if self.spend >= self.max_usd and not critical:
            return False
        if self.spend >= self.max_usd * 1.25:
            return False
        return True

    def record(self, cost: float) -> None:
        self._roll()
        self.spend += max(0.0, cost)
        self.hits.append(time.time())
