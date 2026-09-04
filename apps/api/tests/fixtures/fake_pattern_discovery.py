#!/usr/bin/env python
"""Test double for scripts/pattern_discovery.py.

Accepts the same CLI flags the API passes, writes --json-out in the real report
shape, then exits. Optional PATTERN_DISCOVERY_TEST_SLEEP holds RUNNING so the
409-while-busy test can fire a second POST.
"""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--symbols", default="BTC_USDT,ETH_USDT,SOL_USDT,DOGE_USDT")
ap.add_argument("--timeframe", default="4h")
ap.add_argument("--lookback-days", type=int, default=365)
ap.add_argument("--forward-bars", type=int, default=6)
ap.add_argument("--favorable-return", type=float, default=0.03)
ap.add_argument("--warmup", type=int, default=60)
ap.add_argument("--max-conditions", type=int, default=3)
ap.add_argument("--min-sample-size", type=int, default=30)
ap.add_argument("--min-symbols", type=int, default=3)
ap.add_argument("--baseline-multiple", type=float, default=1.5)
ap.add_argument("--is-bars", type=int, default=180)
ap.add_argument("--oos-bars", type=int, default=60)
ap.add_argument("--cache", default="")
ap.add_argument("--report", default="report.md")
ap.add_argument("--json-out", default="")
ap.add_argument("--report-top-n", type=int, default=20)
args = ap.parse_args()

sleep_s = float(os.environ.get("PATTERN_DISCOVERY_TEST_SLEEP", "0") or "0")
if sleep_s > 0:
    time.sleep(sleep_s)

fail = os.environ.get("PATTERN_DISCOVERY_TEST_FAIL", "")
if fail:
    print("fake discovery forced failure", flush=True)
    raise SystemExit(2)

json_path = Path(args.json_out) if args.json_out else Path(args.report).with_suffix(".json")
md_path = Path(args.report)
payload = {
    "id": "discovered_1",
    "name": "Discovered LONG #1 (1 cond, n=40)",
    "direction": "LONG",
    "timeframe": args.timeframe,
    "conditions": [{"field": "RSI", "op": "<", "value": 30}],
    "config": {},
}
report = {
    "generatedAt": "2026-09-04",
    "kind": "SIMULATED_HISTORICAL_OUTCOME",
    "params": vars(args),
    "symbols": [s.strip().upper() for s in args.symbols.split(",") if s.strip()],
    "depth": {"BTC_USDT": {"bars": 100, "spanDays": 30, "evaluableBars": 40}},
    "baseline": {"rate": 0.20, "n": 200},
    "survivors": [
        {
            "conditions": payload["conditions"],
            "direction": "LONG",
            "n": 40,
            "symbols": ["BTC_USDT", "ETH_USDT", "SOL_USDT"],
            "winRate": 0.42,
            "expectancy": 0.031,
            "baselineRate": 0.20,
            "walkForward": {"isMean": 0.04, "oosMean": 0.03, "robustness": "OK"},
            "flags": [],
            "strategyPayload": payload,
        }
    ],
    "totalCandidatesEvaluated": 12,
    "totalRejected": 11,
    "runtimeS": 0.05,
}
json_path.parent.mkdir(parents=True, exist_ok=True)
json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
md_path.parent.mkdir(parents=True, exist_ok=True)
md_path.write_text("# fake pattern discovery\n", encoding="utf-8")
print(f"wrote {json_path}", flush=True)
raise SystemExit(0)
