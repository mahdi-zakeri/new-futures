from app.analytics.engine import Klines, intel_to_dict, score_universe


def _ticker(symbol: str, last: float, high: float, low: float, chg: float, vol: float, **extra):
    row = {
        "symbol": symbol,
        "lastPrice": last,
        "bid1": last * 0.9999,
        "ask1": last * 1.0001,
        "high24Price": high,
        "lower24Price": low,
        "riseFallRate": chg,
        "volume24": vol,
        "amount24": vol * last,
        "holdVol": 1000,
        "fundingRate": extra.get("fundingRate", 0.0001),
        "indexPrice": last,
        "fairPrice": last,
        "riseFallRates": {"r": chg, "r7": extra.get("r7", chg), "r30": extra.get("r30", chg)},
    }
    return row


def test_btw_outranks_btc_on_unusual_volatility():
    btc = _ticker("BTC_USDT", 70000, 71000, 69000, 0.01, 2_000_000)
    btw = _ticker(
        "BTW_USDT",
        0.37,
        0.695,
        0.262,
        -0.37,
        1_300_000,
        r7=0.71,
        r30=4.51,
        fundingRate=0.000376,
    )
    quiet = _ticker("AAA_USDT", 1.0, 1.01, 0.99, 0.002, 5000)
    ranked = score_universe([btc, btw, quiet])
    by_sym = {r.symbol: r for r in ranked}
    assert by_sym["BTW_USDT"].volatility_score > by_sym["BTC_USDT"].volatility_score
    assert by_sym["BTW_USDT"].unusual_vol is True
    assert by_sym["BTW_USDT"].opportunity_score > by_sym["AAA_USDT"].opportunity_score
    payload = intel_to_dict(by_sym["BTW_USDT"])
    assert "percentile" in payload["answers"]["vol_unusual"]
    assert payload["scores"]["opportunity"] == by_sym["BTW_USDT"].opportunity_score


def test_klines_mark_vol_increasing():
    closes = [100.0] * 30 + [100, 104, 110, 125, 140, 155, 170, 160, 180, 200]
    highs = [c * 1.08 for c in closes]
    lows = [c * 0.92 for c in closes]
    hour4 = Klines(
        interval="Hour4",
        time=list(range(len(closes))),
        open=closes,
        high=highs,
        low=lows,
        close=closes,
        vol=[1.0] * len(closes),
        amount=[1.0] * len(closes),
    )
    t = _ticker("MOV_USDT", 200, 220, 90, 0.5, 999999, r7=1.2, r30=2.0)
    ranked = score_universe([t], klines={"MOV_USDT": {"Hour4": hour4}})
    assert ranked[0].coverage.startswith("ticker")
    assert ranked[0].vol_increasing is True
    assert ranked[0].range_24h > 0.5
