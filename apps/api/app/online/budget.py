"""Request/byte budgets. Exceeded → stop online consumption (no silent continue)."""

from __future__ import annotations

import time
from typing import Any


def _bucket() -> dict[str, Any]:
    return {"requests": 0, "bytes": 0, "reset_at": 0.0}


class OnlineBudget:
    def __init__(self) -> None:
        self.hour = _bucket()
        self.day = _bucket()
        self.denied_budget = 0

    def _roll(self, now: float) -> None:
        if now >= self.hour["reset_at"]:
            self.hour = {"requests": 0, "bytes": 0, "reset_at": now + 3600.0}
        if now >= self.day["reset_at"]:
            self.day = {"requests": 0, "bytes": 0, "reset_at": now + 86400.0}

    def would_exceed(
        self,
        *,
        hourly_requests: int,
        hourly_bytes: int,
        daily_requests: int,
        daily_bytes: int,
        extra_bytes: int = 0,
    ) -> str | None:
        now = time.time()
        self._roll(now)
        if hourly_requests and self.hour["requests"] + 1 > hourly_requests:
            return "HOURLY_REQUESTS"
        if daily_requests and self.day["requests"] + 1 > daily_requests:
            return "DAILY_REQUESTS"
        if hourly_bytes and self.hour["bytes"] + extra_bytes > hourly_bytes:
            return "HOURLY_BYTES"
        if daily_bytes and self.day["bytes"] + extra_bytes > daily_bytes:
            return "DAILY_BYTES"
        return None

    def add(self, *, requests: int = 1, nbytes: int = 0) -> None:
        now = time.time()
        self._roll(now)
        self.hour["requests"] += requests
        self.day["requests"] += requests
        self.hour["bytes"] += max(0, nbytes)
        self.day["bytes"] += max(0, nbytes)

    def snapshot(self) -> dict[str, Any]:
        now = time.time()
        self._roll(now)
        return {"hour": dict(self.hour), "day": dict(self.day), "deniedBudget": self.denied_budget}
