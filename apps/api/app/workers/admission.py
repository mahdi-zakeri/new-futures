"""Symbol Admission Gate — pure tier decision for Tier 1 (kline+depth) enrichment.

Tier 0 (ticker-only) covers the full universe unconditionally and is untouched by this module.
Tier 1 admission is the union of: top-N rank, the unusualVol flag, a restricted_universe()
override, and (new) a volume/liquidity threshold with hysteresis + dwell-time debounce.
"""

from __future__ import annotations

from dataclasses import dataclass

REASON_RESTRICTED = "RESTRICTED"
REASON_RANK = "RANK"
REASON_UNUSUAL_VOL = "UNUSUAL_VOL"
REASON_VOLUME_THRESHOLD = "VOLUME_THRESHOLD"
REASON_NONE = "NONE"


@dataclass(frozen=True)
class AdmissionState:
    tier: int
    reason: str
    below_exit_since: float | None = None


def evaluate_admission(
    *,
    in_rank_set: bool,
    unusual_vol: bool,
    restricted: bool,
    amount_24h: float,
    now: float,
    prior: AdmissionState | None,
    entry_threshold: float,
    exit_threshold: float,
    dwell_seconds: float,
) -> AdmissionState:
    """Return the symbol's next tier + reason. O(1), no I/O.

    Priority: RESTRICTED > RANK > UNUSUAL_VOL > VOLUME_THRESHOLD > NONE. The volume criterion
    only ever adds symbols to Tier 1 — it never overrides the others out.
    """
    if restricted:
        return AdmissionState(1, REASON_RESTRICTED)
    if in_rank_set:
        return AdmissionState(1, REASON_RANK)
    if unusual_vol:
        return AdmissionState(1, REASON_UNUSUAL_VOL)

    if prior is not None and prior.tier == 1 and prior.reason == REASON_VOLUME_THRESHOLD:
        if amount_24h >= exit_threshold:
            return AdmissionState(1, REASON_VOLUME_THRESHOLD)
        since = prior.below_exit_since if prior.below_exit_since is not None else now
        if now - since >= dwell_seconds:
            return AdmissionState(0, REASON_NONE)
        return AdmissionState(1, REASON_VOLUME_THRESHOLD, since)

    if amount_24h >= entry_threshold:
        return AdmissionState(1, REASON_VOLUME_THRESHOLD)
    return AdmissionState(0, REASON_NONE)
