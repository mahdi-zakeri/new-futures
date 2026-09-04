#!/usr/bin/env python
"""Retroactive MFE/MAE reconstruction for closed live trades — read-only, public Ourbit kline
data only (never touches the live account). Per-trade MFE/MAE isn't populated for live trades
today (app/trading/performance/ourbit_live.py hardcodes them to None); this fills that gap by
replaying each trade's own entryTime->exitTime window against real historical candles and
measuring the actual realized max-favorable/max-adverse excursion.

Same fetch/rate-limit approach as scripts/pattern_discovery.py: OurbitClient.kline() (the
existing public kline endpoint, no new integration), asyncio.Semaphore(4) bounded concurrency,
online_scope(...) per call. Meant to be launched as a background subprocess (see
app/trading/mae_reconstruction_jobs.py, mirroring app/trading/pattern_discovery_jobs.py's
existing subprocess + file-backed-status pattern) — never on the API request path, since up to
500 trades x one remote fetch each is real network time.

    python scripts/reconstruct_mae.py --trades-file trades.json --json-out result.json
"""

from __future__ import annotations

import argparse
import asyncio
import functools
import json
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "api"))
print = functools.partial(print, flush=True)  # type: ignore[assignment]

from app.analytics.engine import Klines  # noqa: E402
from app.config import Settings  # noqa: E402
from app.online.scope import online_scope  # noqa: E402
from app.ourbit.rest import OurbitClient  # noqa: E402

# Duration-based interval choice: fine enough to capture real intrabar excursions without
# requesting an unreasonably large single window for long-held trades.
_DURATION_INTERVAL = (
    (24 * 3600, "Min1"),
    (7 * 24 * 3600, "Min15"),
    (float("inf"), "Hour4"),
)


def _interval_for_duration(duration_s: float) -> str:
    for cutoff, iv in _DURATION_INTERVAL:
        if duration_s <= cutoff:
            return iv
    return "Hour4"


async def _fetch_window(client: OurbitClient, symbol: str, interval: str, start: int, end: int) -> Klines | None:
    try:
        # Reuses the same registered online-data feature scripts/pattern_discovery.py already
        # uses for historical kline pulls (app/online/registry.py) — an unregistered feature
        # name would be silently denied by the online gate in production.
        with online_scope("research_klines", data_type="candles", symbol=symbol, timeframe=interval, refresh="on_demand"):
            raw = await client.kline(symbol, interval, start=start, end=end)
    except Exception as exc:  # noqa: BLE001
        print(f"  ! {symbol} {interval} [{start}-{end}]: {type(exc).__name__} {exc}")
        return None
    kl = Klines.from_api(interval, raw if isinstance(raw, dict) else {})
    if not kl.close:
        return None
    return kl


def _mfe_mae_from_window(kl: Klines, entry_price: float, direction: str) -> dict[str, Any]:
    hi = max(kl.high)
    lo = min(kl.low)
    if direction == "SHORT":
        mfe = entry_price - lo  # favorable = price falling
        mae = hi - entry_price  # adverse = price rising
    else:
        mfe = hi - entry_price  # favorable = price rising
        mae = entry_price - lo  # adverse = price falling
    mfe = max(0.0, mfe)
    mae = max(0.0, mae)
    return {
        "mfe": round(mfe, 8),
        "mae": round(mae, 8),
        "mfePct": round(mfe / entry_price, 6) if entry_price else None,
        "maePct": round(mae / entry_price, 6) if entry_price else None,
        "barsUsed": len(kl.close),
    }


async def reconstruct_all(trades: list[dict[str, Any]]) -> dict[str, Any]:
    sem = asyncio.Semaphore(4)
    client = OurbitClient(Settings())
    out: dict[str, Any] = {}
    skipped = 0

    async def one(trade: dict[str, Any]) -> None:
        nonlocal skipped
        tid = str(trade.get("id") or "")
        symbol = str(trade.get("symbol") or "").upper()
        entry_time = trade.get("entryTime")
        exit_time = trade.get("exitTime")
        entry_price = trade.get("entryPrice")
        direction = str(trade.get("direction") or "LONG").upper()
        if not tid or not symbol or entry_time is None or exit_time is None or entry_price is None:
            skipped += 1
            return
        duration = max(1.0, float(exit_time) - float(entry_time))
        interval = _interval_for_duration(duration)
        async with sem:
            kl = await _fetch_window(client, symbol, interval, int(float(entry_time)), int(float(exit_time)))
        if kl is None or not kl.close:
            skipped += 1
            return
        result = _mfe_mae_from_window(kl, float(entry_price), direction)
        result["interval"] = interval
        out[tid] = result

    print(f"reconstructing MFE/MAE for {len(trades)} trades ...")
    try:
        await asyncio.gather(*(one(t) for t in trades))
    finally:
        await client.aclose()
    print(f"computed {len(out)} / {len(trades)} (skipped {skipped})")
    return {"results": out, "computed": len(out), "skipped": skipped, "total": len(trades)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--trades-file", required=True, help="JSON array of trades: id, symbol, direction, entryTime, exitTime, entryPrice.")
    ap.add_argument("--json-out", required=True)
    args = ap.parse_args()

    trades = json.loads(Path(args.trades_file).read_text())
    if not isinstance(trades, list):
        print("trades-file must contain a JSON array")
        return 2

    t0 = time.perf_counter()
    payload = asyncio.run(reconstruct_all(trades))
    payload["runtimeS"] = time.perf_counter() - t0

    Path(args.json_out).write_text(json.dumps(payload, indent=2))
    print(f"wrote {args.json_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
