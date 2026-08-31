from app.trading.describe import describe_signal


def test_describe_invalidated_includes_when_and_why():
    row = describe_signal(
        {
            "direction": "LONG",
            "strategy": "MomentumBreakoutLong",
            "status": "INVALIDATED",
            "createdAt": 1_700_000_000.0,
            "statusAt": 1_700_000_400.0,
            "statusReason": "NO_SIGNAL_DATA_STALE",
            "confidenceScore": 81,
            "session": "LONDON",
            "marketRegime": "TREND_UP",
            "timeframe": "15m",
            "reasons": {
                "passed": ["15m trend up", "volume 1.8x"],
                "failed": ["NO_SIGNAL_DATA_STALE"],
                "warnings": [],
            },
            "events": [
                {
                    "type": "SignalInvalidated",
                    "ts": 1_700_000_400.0,
                    "reason": "NO_SIGNAL_DATA_STALE",
                }
            ],
        }
    )
    assert "2023-" in (row["generatedAtIso"] or "")
    assert "INVALIDATED" in row["summary"]
    assert row["whyGenerated"] == ["15m trend up", "volume 1.8x"]
    assert any("stale" in x.lower() for x in row["whyClosed"])
    assert row["closedAtIso"]


def test_describe_candidate_is_not_called_a_trade():
    row = describe_signal(
        {
            "direction": "SHORT",
            "strategy": "MeanReversion",
            "status": "CANDIDATE",
            "createdAt": 1_700_000_000.0,
            "reasons": {"passed": ["RSI extreme"], "failed": ["regime not RANGE"], "warnings": []},
        }
    )
    assert "CANDIDATE" in row["summary"]
    assert any("RANGE" in x for x in row["whyClosed"])
