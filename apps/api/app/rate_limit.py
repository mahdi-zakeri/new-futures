"""Shared slowapi Limiter — a standalone module so route files (e.g. app/api/ai.py) can import
it without a circular import through app/main.py (main.py imports those routers before it would
otherwise define this)."""

from __future__ import annotations

from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address, default_limits=["120/minute"])
