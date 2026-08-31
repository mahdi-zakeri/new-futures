"""Shapes and gate-field descriptors for the drill-down funnel.

No threshold VALUES live here — only field names (where in `snap` to read the actual value,
which key in a strategy's own config holds the threshold). Every number is read live from the
strategy's config at evaluation time; nothing here is a second copy of a gate constant.
"""

from __future__ import annotations

from typing import Any, Literal

Comparator = Literal[">=", "<="]

# Coherent cross-timeframe patterns (from the existing detect_pattern()) that Stage 3 treats as
# a real structural move rather than single-timeframe noise. Configurable via `patterns=`.
DEFAULT_COHERENT_PATTERNS = ("SUSTAINED", "FULL_EXPANSION", "HTF_EXPANSION")

# Single-threshold numeric gates common across strategies. Each entry: (gate label, path into
# `snap` for the actual value, candidate config keys to try (first present wins), comparator).
# Only gates that reduce to one number vs one threshold belong here — see module docstring.
GATE_DESCRIPTORS: tuple[dict[str, Any], ...] = (
    {
        "gate": "relative_volume",
        "snap_path": ("values", "relative_volume"),
        "config_keys": ("min_relative_volume",),
        "comparator": ">=",
    },
    {
        "gate": "liquidity",
        "snap_path": ("liquidityScore",),
        "config_keys": ("min_liquidity_score",),
        "comparator": ">=",
    },
    {
        "gate": "spread_percentage",
        "snap_path": ("values", "spread_percentage"),
        "config_keys": ("max_spread_percentage",),
        "comparator": "<=",
    },
)

# RSI band threshold key names differ by strategy (momentum strategies: rsi_min/rsi_max;
# mean_reversion: rsi_os/rsi_ob) — tried in order, first pair fully present in the strategy's
# config wins. Still zero hardcoded threshold VALUES, only the two possible key-name pairs.
RSI_BAND_CONFIG_KEYS: tuple[tuple[str, str], ...] = (("rsi_min", "rsi_max"), ("rsi_os", "rsi_ob"))


def get_path(d: dict[str, Any], path: tuple[str, ...]) -> Any:
    cur: Any = d
    for key in path:
        if not isinstance(cur, dict):
            return None
        cur = cur.get(key)
    return cur
