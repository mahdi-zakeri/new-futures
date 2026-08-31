"""Thin gate used by trading. Does not import LangChain or OpenRouter."""

from __future__ import annotations

from typing import Any


def should_block_entry(signal: dict[str, Any]) -> bool:
    ai = signal.get("aiContext") or {}
    if ai.get("status") != "CONFLICT":
        return False
    if ai.get("blocksEntry") is True:
        return True
    try:
        from app.config import get_settings

        return bool(get_settings().ai_conflict_blocks_new_entries)
    except Exception:
        return False
