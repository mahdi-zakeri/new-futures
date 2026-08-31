"""TTL cache keyed by task + context hash. Memory first; Redis optional."""

from __future__ import annotations

import hashlib
import json
import time
from typing import Any


def context_hash(payload: Any) -> str:
    raw = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()[:24]


def cache_key(*, task: str, symbol: str, model: str, prompt_version: str, ctx: str) -> str:
    raw = f"{task}|{symbol}|{model}|{prompt_version}|{ctx}"
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


class TtlCache:
    def __init__(self) -> None:
        self._rows: dict[str, tuple[float, dict[str, Any]]] = {}

    def get(self, key: str) -> dict[str, Any] | None:
        row = self._rows.get(key)
        if not row:
            return None
        exp, val = row
        if exp < time.time():
            self._rows.pop(key, None)
            return None
        return val

    def set(self, key: str, value: dict[str, Any], ttl_s: float) -> None:
        self._rows[key] = (time.time() + max(1.0, ttl_s), value)
        if len(self._rows) > 2000:
            now = time.time()
            dead = [k for k, (e, _) in self._rows.items() if e < now]
            for k in dead:
                self._rows.pop(k, None)
