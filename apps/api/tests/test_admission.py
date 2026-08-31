from app.workers.admission import (
    REASON_NONE,
    REASON_RANK,
    REASON_RESTRICTED,
    REASON_UNUSUAL_VOL,
    REASON_VOLUME_THRESHOLD,
    AdmissionState,
    evaluate_admission,
)

ENTRY = 5_000_000.0
EXIT = 3_000_000.0
DWELL = 120.0


def _eval(amount_24h, prior=None, now=1_000.0, **overrides):
    kwargs = dict(
        in_rank_set=False,
        unusual_vol=False,
        restricted=False,
        amount_24h=amount_24h,
        now=now,
        prior=prior,
        entry_threshold=ENTRY,
        exit_threshold=EXIT,
        dwell_seconds=DWELL,
    )
    kwargs.update(overrides)
    return evaluate_admission(**kwargs)


def test_below_both_thresholds_stays_tier_0():
    result = _eval(amount_24h=1_000_000.0)
    assert result.tier == 0
    assert result.reason == REASON_NONE


def test_crossing_entry_threshold_promotes_to_tier_1():
    result = _eval(amount_24h=6_000_000.0)
    assert result.tier == 1
    assert result.reason == REASON_VOLUME_THRESHOLD


def test_below_exit_within_dwell_stays_tier_1():
    admitted = AdmissionState(1, REASON_VOLUME_THRESHOLD, below_exit_since=None)
    result = _eval(amount_24h=2_000_000.0, prior=admitted, now=1_000.0)
    assert result.tier == 1
    assert result.reason == REASON_VOLUME_THRESHOLD
    assert result.below_exit_since == 1_000.0

    result2 = _eval(amount_24h=2_000_000.0, prior=result, now=1_000.0 + DWELL - 1)
    assert result2.tier == 1
    assert result2.reason == REASON_VOLUME_THRESHOLD


def test_below_exit_past_dwell_demotes_to_tier_0():
    admitted = AdmissionState(1, REASON_VOLUME_THRESHOLD, below_exit_since=1_000.0)
    result = _eval(amount_24h=2_000_000.0, prior=admitted, now=1_000.0 + DWELL)
    assert result.tier == 0
    assert result.reason == REASON_NONE


def test_recovering_above_exit_clears_dwell_timer():
    admitted = AdmissionState(1, REASON_VOLUME_THRESHOLD, below_exit_since=1_000.0)
    result = _eval(amount_24h=4_000_000.0, prior=admitted, now=1_010.0)
    assert result.tier == 1
    assert result.reason == REASON_VOLUME_THRESHOLD
    assert result.below_exit_since is None


def test_rank_admits_regardless_of_volume():
    result = _eval(amount_24h=0.0, in_rank_set=True)
    assert result.tier == 1
    assert result.reason == REASON_RANK


def test_unusual_vol_admits_regardless_of_volume():
    result = _eval(amount_24h=0.0, unusual_vol=True)
    assert result.tier == 1
    assert result.reason == REASON_UNUSUAL_VOL


def test_restricted_admits_regardless_of_volume():
    result = _eval(amount_24h=0.0, restricted=True)
    assert result.tier == 1
    assert result.reason == REASON_RESTRICTED
