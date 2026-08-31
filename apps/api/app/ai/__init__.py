"""Side-car AI intelligence. Never executes trades. Trading must not import LangChain from here except via runtime enqueue helpers."""

from app.ai.gate import should_block_entry
from app.ai.runtime import get_runtime, on_market_tick, on_new_signals, reset_runtime

__all__ = ["get_runtime", "on_market_tick", "on_new_signals", "reset_runtime", "should_block_entry"]
