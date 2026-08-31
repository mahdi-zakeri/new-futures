"""Open after consecutive provider failures. Trading never waits on this."""

from __future__ import annotations

import time


class CircuitBreaker:
    def __init__(self, failures: int = 5, cool_s: float = 300.0) -> None:
        self.failures = failures
        self.cool_s = cool_s
        self.fails = 0
        self.opened_at = 0.0

    def allow(self) -> bool:
        if self.opened_at and (time.time() - self.opened_at) < self.cool_s:
            return False
        if self.opened_at and (time.time() - self.opened_at) >= self.cool_s:
            self.opened_at = 0.0
            self.fails = 0
        return True

    def success(self) -> None:
        self.fails = 0
        self.opened_at = 0.0

    def failure(self) -> None:
        self.fails += 1
        if self.fails >= self.failures:
            self.opened_at = time.time()

    @property
    def open(self) -> bool:
        return not self.allow()
