#!/usr/bin/env python3
"""One-shot shadow comparison: contract-count RVOL vs USDT-notional RVOL.

Not a production endpoint. Fetches public Ourbit contract klines and reports how often
the two methods disagree on VOLUME_RULES / funnel thresholds (1.5 / 2.0 / 3.0).

Run from repo root:
    python scripts/shadow_rvol_notional.py
"""
from __future__ import annotations

import json
import math
import statistics
import sys
import urllib.request

BASE = "https://futures.ourbit.com"
INTERVAL = "Min15"
SAMPLE_SYMBOLS = 25
THRESHOLDS = (1.5, 2.0, 3.0)  # VOLUME_RULES + funnel min_relative_volume default
WINDOW = 20


def _get(path: str) -> object:
    url = f"{BASE}{path}"
    req = urllib.request.Request(url, headers={"User-Agent": "ourbit-shadow-rvol/1"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())


def _payload(raw: object) -> object:
    if isinstance(raw, dict) and "data" in raw:
        return raw["data"]
    return raw


def rvol(series: list[float], n: int = WINDOW) -> float | None:
    if len(series) < n:
        return None
    avg = sum(series[-n:]) / n
    if avg <= 0:
        return None
    return series[-1] / avg


def _floats(xs: object) -> list[float]:
    out: list[float] = []
    for x in xs or []:
        try:
            out.append(float(x))
        except (TypeError, ValueError):
            out.append(0.0)
    return out


def percentiles(xs: list[float], ps: tuple[int, ...]) -> dict[str, float]:
    if not xs:
        return {}
    s = sorted(xs)
    out: dict[str, float] = {}
    for p in ps:
        if p <= 0:
            out[f"p{p}"] = s[0]
            continue
        if p >= 100:
            out[f"p{p}"] = s[-1]
            continue
        k = (len(s) - 1) * p / 100.0
        lo = math.floor(k)
        hi = math.ceil(k)
        if lo == hi:
            out[f"p{p}"] = s[lo]
        else:
            out[f"p{p}"] = s[lo] * (hi - k) + s[hi] * (k - lo)
    return out


def main() -> int:
    tickers = _payload(_get("/api/v1/contract/ticker"))
    if not isinstance(tickers, list):
        print("unexpected ticker payload", file=sys.stderr)
        return 1
    ranked = []
    for t in tickers:
        if not isinstance(t, dict):
            continue
        sym = str(t.get("symbol") or "")
        if not sym.endswith("_USDT"):
            continue
        amt24 = float(t.get("amount24") or 0)
        ranked.append((amt24, sym))
    ranked.sort(reverse=True)
    symbols = [s for _, s in ranked[:SAMPLE_SYMBOLS]]

    completeness: list[dict[str, object]] = []
    old_vals: list[float] = []
    new_vals: list[float] = []
    ratios: list[float] = []
    disagree = {t: 0 for t in THRESHOLDS}
    compared = 0
    skipped_incomplete = 0
    symbols_ok = 0

    for sym in symbols:
        raw = _payload(_get(f"/api/v1/contract/kline/{sym}?interval={INTERVAL}"))
        if not isinstance(raw, dict):
            completeness.append({"symbol": sym, "ok": False, "reason": "non-dict kline"})
            continue
        vol = _floats(raw.get("vol"))
        amount = _floats(raw.get("amount"))
        n_vol, n_amt = len(vol), len(amount)
        zeros_amt = sum(1 for x in amount if x <= 0)
        row = {
            "symbol": sym,
            "vol_len": n_vol,
            "amount_len": n_amt,
            "len_match": n_vol == n_amt and n_vol > 0,
            "amount_zeros": zeros_amt,
            "amount_last": amount[-1] if amount else None,
            "vol_last": vol[-1] if vol else None,
        }
        completeness.append(row)
        if n_vol == 0 or n_amt == 0 or n_vol != n_amt:
            skipped_incomplete += 1
            continue
        symbols_ok += 1
        for i in range(WINDOW - 1, n_amt):
            o = rvol(vol[: i + 1])
            n = rvol(amount[: i + 1])
            if o is None or n is None:
                continue
            compared += 1
            old_vals.append(o)
            new_vals.append(n)
            if o > 0:
                ratios.append(n / o)
            for t in THRESHOLDS:
                if (o >= t) != (n >= t):
                    disagree[t] += 1

    report = {
        "interval": INTERVAL,
        "symbols_requested": symbols,
        "symbols_with_aligned_amount": symbols_ok,
        "symbols_incomplete": skipped_incomplete,
        "bars_compared": compared,
        "disagreement": {
            str(t): {
                "count": disagree[t],
                "rate": (disagree[t] / compared) if compared else None,
            }
            for t in THRESHOLDS
        },
        "ratio_of_ratios_notional_over_contracts": {
            "n": len(ratios),
            "mean": statistics.fmean(ratios) if ratios else None,
            "stdev": statistics.pstdev(ratios) if len(ratios) > 1 else None,
            **percentiles(ratios, (10, 25, 50, 75, 90, 95)),
            "min": min(ratios) if ratios else None,
            "max": max(ratios) if ratios else None,
        },
        "rvol_contracts": {
            "mean": statistics.fmean(old_vals) if old_vals else None,
            **percentiles(old_vals, (50, 90, 95)),
        },
        "rvol_notional": {
            "mean": statistics.fmean(new_vals) if new_vals else None,
            **percentiles(new_vals, (50, 90, 95)),
        },
        "completeness": completeness,
    }
    json.dump(report, sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
