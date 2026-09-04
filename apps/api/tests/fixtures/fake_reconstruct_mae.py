#!/usr/bin/env python
"""Test double for scripts/reconstruct_mae.py.

Accepts the same CLI flags the job wrapper passes, writes --json-out in the real report
shape, then exits. Optional MAE_RECONSTRUCTION_TEST_SLEEP holds RUNNING so the
busy-lock test can fire a second start. MAE_RECONSTRUCTION_TEST_FAIL forces a non-zero exit.
"""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--trades-file", required=True)
ap.add_argument("--json-out", required=True)
args = ap.parse_args()

sleep_s = float(os.environ.get("MAE_RECONSTRUCTION_TEST_SLEEP", "0") or "0")
if sleep_s > 0:
    time.sleep(sleep_s)

if os.environ.get("MAE_RECONSTRUCTION_TEST_FAIL", ""):
    print("fake reconstruction forced failure", flush=True)
    raise SystemExit(2)

trades = json.loads(Path(args.trades_file).read_text())
results = {}
for t in trades:
    tid = str(t.get("id") or "")
    if not tid:
        continue
    results[tid] = {"mfe": 12.34, "mae": 5.67, "mfePct": 0.05, "maePct": 0.02, "barsUsed": 40, "interval": "Min1"}

payload = {"results": results, "computed": len(results), "skipped": len(trades) - len(results), "total": len(trades), "runtimeS": 0.02}
Path(args.json_out).write_text(json.dumps(payload, indent=2), encoding="utf-8")
print(f"wrote {args.json_out}", flush=True)
raise SystemExit(0)
