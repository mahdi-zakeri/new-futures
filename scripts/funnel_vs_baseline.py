#!/usr/bin/env python
"""Compare funnel Stages 1–4 pre-filter (Arm A) vs Stage 5/replay on the full sample (Arm B).

Does not modify the funnel engine, Stage 5, or evaluate_all. Outcomes come from the real
ReplaySession path (create_session → run → trades). Funnel membership at trade entry is
reconstructed with the real stage2/3/4 functions on historically sliced klines.

    PYTHONPATH=apps/api python scripts/funnel_vs_baseline.py --dry-run
    PYTHONPATH=apps/api python scripts/funnel_vs_baseline.py --top-n 20

Not a forecast. Historical numbers describe these bars only.
"""

from __future__ import annotations

import argparse
import asyncio
import functools
import statistics
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "api"))
# Line-buffer when stdout is a pipe (research runs are often captured).
print = functools.partial(print, flush=True)  # type: ignore[assignment]

import orjson  # noqa: E402

from app.analytics.engine import Klines  # noqa: E402
from app.config import Settings  # noqa: E402
from app.online.scope import online_scope  # noqa: E402
from app.ourbit.rest import OurbitClient  # noqa: E402
from app.storage.memory import MemoryStore  # noqa: E402
from app.trading.activity.engine import refresh_activity  # noqa: E402
from app.trading.activity.schema import ACTIVITY_TFS  # noqa: E402
from app.trading.features import TF_MAP  # noqa: E402
from app.trading.funnel.engine import (  # noqa: E402
    DEFAULT_COHERENT_PATTERNS,
    DEFAULT_TOP_K,
    stage1_eligibility,
    stage2_activity,
    stage3_coherence,
    stage4_routing,
)
from app.trading.mtf import bar_ms, to_ms  # noqa: E402
from app.trading.replay import ReplayError, create_session  # noqa: E402
from app.trading.strategies import STRATEGIES  # noqa: E402
from app.trading.vol_expansion.engine import refresh_vol_expansion  # noqa: E402

ACTIVITY_INTERVALS = tuple(TF_MAP[tf] for tf in ACTIVITY_TFS if tf in TF_MAP)
PRIMARY_TF = "15m"
PRIMARY_IV = TF_MAP[PRIMARY_TF]
MIN_TRADES_FOR_CLAIM = 30
MIN_ARM_A_FOR_CLAIM = 15


def _unwrap(payload: Any) -> Any:
    if isinstance(payload, dict) and "data" in payload:
        return payload["data"]
    return payload


def _ticker_rows(payload: Any) -> list[dict[str, Any]]:
    data = _unwrap(payload)
    if isinstance(data, dict) and data.get("symbol"):
        return [data]
    if isinstance(data, list):
        return [r for r in data if isinstance(r, dict) and r.get("symbol")]
    return []


def _amount24(row: dict[str, Any]) -> float:
    for key in ("amount24", "amount24h", "turnover24h"):
        raw = row.get(key)
        if raw is None:
            continue
        try:
            return float(raw)
        except (TypeError, ValueError):
            continue
    return 0.0


def _summarize(trades: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(trades)
    if not n:
        return {
            "n": 0,
            "wins": 0,
            "losses": 0,
            "winRate": None,
            "expectancy": None,
            "averageR": None,
            "netPnl": 0.0,
            "symbols": 0,
            "strategies": {},
            "coverage": "PARTIAL",
        }
    nets = [float(t["netPnl"]) for t in trades]
    wins = [x for x in nets if x > 0]
    losses = [x for x in nets if x < 0]
    rs = [float(t.get("r") or 0.0) for t in trades]
    by_sid = Counter(str(t.get("strategyId") or "") for t in trades)
    return {
        "n": n,
        "wins": len(wins),
        "losses": len(losses),
        "winRate": round(len(wins) / n, 4),
        "expectancy": round(sum(nets) / n, 6),
        "averageR": round(sum(rs) / n, 4),
        "netPnl": round(sum(nets), 6),
        "symbols": len({str(t.get("symbol")) for t in trades}),
        "strategies": dict(by_sid),
        "coverage": "PARTIAL" if n < MIN_TRADES_FOR_CLAIM else "FULL",
    }


def _fmt(v: Any, digits: int = 4) -> str:
    if v is None:
        return "n/a"
    if isinstance(v, float):
        return f"{v:.{digits}f}"
    return str(v)


def _depth_row(fetched: dict[str, dict[str, Klines]], interval: str) -> dict[str, Any]:
    counts: list[int] = []
    spans: list[float] = []
    for per in fetched.values():
        kl = per.get(interval)
        if not kl or not kl.time:
            continue
        counts.append(len(kl.close))
        if len(kl.time) >= 2:
            spans.append((to_ms(kl.time[-1]) - to_ms(kl.time[0])) / 86_400_000.0)
    if not counts:
        return {"interval": interval, "symbols": 0, "minBars": 0, "medianBars": 0, "maxBars": 0, "medianSpanDays": 0.0}
    return {
        "interval": interval,
        "symbols": len(counts),
        "minBars": min(counts),
        "medianBars": int(statistics.median(counts)),
        "maxBars": max(counts),
        "medianSpanDays": round(statistics.median(spans), 2) if spans else 0.0,
    }


async def fetch_tickers(client: OurbitClient) -> list[dict[str, Any]]:
    with online_scope("ingest_tickers", data_type="ticker", refresh="on_demand"):
        raw = await client.ticker()
    rows = _ticker_rows(raw)
    usdt = [r for r in rows if str(r.get("symbol") or "").endswith("_USDT")]
    usdt.sort(key=_amount24, reverse=True)
    return usdt


async def fetch_klines(client: OurbitClient, symbols: list[str]) -> dict[str, dict[str, Klines]]:
    """Same OurbitClient + Klines.from_api + online_scope pattern as continuation_research."""
    sem = asyncio.Semaphore(4)
    out: dict[str, dict[str, Klines]] = {s: {} for s in symbols}

    async def one(symbol: str, interval: str) -> None:
        async with sem:
            try:
                with online_scope(
                    "research_klines",
                    data_type="candles",
                    symbol=symbol,
                    timeframe=interval,
                    refresh="on_demand",
                ):
                    raw = await client.kline(symbol, interval)
            except Exception as exc:  # noqa: BLE001
                print(f"  ! {symbol} {interval}: {type(exc).__name__} {exc}")
                return
            kl = Klines.from_api(interval, raw if isinstance(raw, dict) else _unwrap(raw) or {})
            if kl.close:
                out[symbol][interval] = kl

    tasks = [one(sym, iv) for sym in symbols for iv in ACTIVITY_INTERVALS]
    print(f"fetching {len(symbols)} symbols × {len(ACTIVITY_INTERVALS)} intervals ({len(tasks)} requests) ...")
    await asyncio.gather(*tasks)
    return {s: m for s, m in out.items() if PRIMARY_IV in m and len(m[PRIMARY_IV].close) >= 80}


def load_store(fetched: dict[str, dict[str, Klines]]) -> MemoryStore:
    store = MemoryStore()
    for symbol, per in fetched.items():
        store.klines[symbol] = dict(per)
    return store


async def reconstruct_stage4(
    store: MemoryStore,
    symbols: list[str],
    ts_ms: int,
    *,
    timeframe: str,
    top_k: int,
) -> dict[str, Any]:
    """Real stage1–4 on this store at ts_ms. refresh_* slice klines via slice_completed."""
    refresh_vol_expansion(store, symbols=symbols, now_ms=ts_ms)
    refresh_activity(store, symbols=symbols, now_ms=ts_ms)
    eligible = stage1_eligibility(store)
    s2 = await stage2_activity(
        store,
        None,
        eligible,
        timeframe=timeframe,
        top_k=top_k,
        min_activity_score=None,
        min_weight=None,
        eliminated_sample=15,
    )
    s3 = stage3_coherence(
        store,
        s2["survivors"],
        patterns=DEFAULT_COHERENT_PATTERNS,
        eliminated_sample=15,
    )
    s4 = stage4_routing(
        store,
        s3["survivors"],
        entry_timeframe=timeframe,
        eliminated_sample=15,
    )
    pairs: set[tuple[str, str]] = set()
    for row in s4["survivors"]:
        for sid in row.get("candidateStrategies") or []:
            pairs.add((str(row["symbol"]), str(sid)))
    return {
        "ts": ts_ms,
        "eligible": len(eligible),
        "stage2": len(s2["survivors"]),
        "stage3": len(s3["survivors"]),
        "stage4": len(s4["survivors"]),
        "stage2Eliminated": int(s2.get("eliminatedTotal") or 0),
        "stage3Eliminated": int(s3.get("eliminatedTotal") or 0),
        "stage4Eliminated": int(s4.get("eliminatedTotal") or 0),
        "pairs": pairs,
        "pairCount": len(pairs),
    }


def replay_all(
    store: MemoryStore,
    symbols: list[str],
    strategy_ids: list[str],
    *,
    timeframe: str,
    start_ts: int | None,
    end_ts: int | None,
) -> list[dict[str, Any]]:
    trades: list[dict[str, Any]] = []
    n = len(symbols) * len(strategy_ids)
    i = 0
    for symbol in symbols:
        for sid in strategy_ids:
            i += 1
            try:
                session = create_session(
                    store,
                    symbol=symbol,
                    strategy_id=sid,
                    timeframe=timeframe,
                    start_ts=start_ts,
                    end_ts=end_ts,
                )
            except ReplayError as exc:
                print(f"  ! replay skip {symbol} {sid}: {exc}")
                continue
            print(f"  replay {i}/{n} {symbol} {sid} bars={session.end_index - session.start_index + 1}")
            session.run()
            if session.error:
                print(f"  ! replay failed {symbol} {sid}: {session.error}")
                continue
            for t in session.trades:
                row = dict(t)
                row["symbol"] = symbol
                row["strategyId"] = sid
                trades.append(row)
    return trades


def lookup_pairs(snapshots: list[dict[str, Any]], entry_ms: int) -> set[tuple[str, str]] | None:
    hit: dict[str, Any] | None = None
    for snap in snapshots:
        if int(snap["ts"]) <= entry_ms:
            hit = snap
        else:
            break
    if hit is None:
        return None
    return hit["pairs"]


def verdict(arm_a: dict[str, Any], arm_b: dict[str, Any]) -> tuple[str, str]:
    na, nb = int(arm_a["n"]), int(arm_b["n"])
    if nb < MIN_TRADES_FOR_CLAIM or na < MIN_ARM_A_FOR_CLAIM:
        return (
            "TOO_THIN",
            f"Arm B N={nb}, Arm A N={na}. Need at least {MIN_TRADES_FOR_CLAIM} baseline "
            f"trades and {MIN_ARM_A_FOR_CLAIM} funnel-attributed trades before claiming "
            "the pre-filter helps or hurts. Keep Stages 1–4 as an unvalidated narrowing "
            "layer until a larger sample exists.",
        )
    ea, eb = arm_a["expectancy"], arm_b["expectancy"]
    wa, wb = arm_a["winRate"], arm_b["winRate"]
    # Same closed-trade pool; Arm A is a subset. Small expectancy gaps are noise.
    gap = abs(float(ea) - float(eb))
    typical = max(abs(float(eb)), 1e-9)
    if gap / typical < 0.15 and abs(float(wa) - float(wb)) < 0.05:
        return (
            "NO_MATERIAL_DIFFERENCE",
            "In this sample Arm A and Arm B are close on expectancy and win-rate. "
            "That does not prove Stages 1–4 are worthless — they still cut compute — "
            "but it does not show they improve outcomes either. Keep them only if the "
            "operational narrowing is worth the complexity; do not treat them as an "
            "edge until a larger sample says otherwise.",
        )
    if float(ea) > float(eb) and float(wa) >= float(wb) - 0.02:
        return (
            "WEAK_KEEP",
            "Arm A looks better in this window, but it is a subset of Arm B on one "
            "exchange snapshot. Re-run before simplifying or doubling down.",
        )
    if float(ea) < float(eb) and float(wa) <= float(wb) + 0.02:
        return (
            "WEAK_SIMPLIFY",
            "Arm A looks worse: pre-filtering dropped trades that raised baseline "
            "expectancy. Evidence is still one window and one universe size — treat "
            "as a reason to consider running Stage 5 on a larger set, not a deletion order.",
        )
    return (
        "INCONCLUSIVE",
        "Win-rate and expectancy move in different directions (or the gap is messy). "
        "Do not keep, simplify, or remove Stages 1–4 on the basis of this run.",
    )


def write_report(
    path: Path,
    *,
    args: argparse.Namespace,
    symbols: list[str],
    ticker_n: int,
    depth: list[dict[str, Any]],
    snapshots: list[dict[str, Any]],
    arm_a: dict[str, Any],
    arm_b: dict[str, Any],
    unattributed: int,
    runtime_s: float,
    window: dict[str, Any],
    code: str,
    note: str,
) -> None:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    avg = lambda key: round(sum(s[key] for s in snapshots) / len(snapshots), 2) if snapshots else 0.0
    depth_md = [
        "| interval | symbols | min bars | median bars | max bars | median span (days) |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for row in depth:
        depth_md.append(
            f"| {row['interval']} | {row['symbols']} | {row['minBars']} | "
            f"{row['medianBars']} | {row['maxBars']} | {row['medianSpanDays']} |"
        )
    lines = [
        f"# Funnel Stages 1–4 vs ungated Stage 5 — {now}",
        "",
        f"**coverage:** `{arm_b['coverage']}` (Arm B) / `{arm_a['coverage']}` (Arm A)  ",
        f"**runtime:** {runtime_s:.1f}s  ",
        f"**kind:** `SIMULATED_HISTORICAL_OUTCOME` — not a forecast.",
        "",
        "## Verdict",
        "",
        f"**{code}**",
        "",
        note,
        "",
        "## Investigation",
        "",
        "### 1. Can Stages 2/3 run on historically truncated klines?",
        "",
        "Yes for reconstruction, with caveats. `score_timeframe()` and `detect_pattern()` are ",
        "pure functions of closed bars; `refresh_activity()` already calls `slice_completed()`. ",
        "`refresh_vol_expansion()` likewise scores at `now_ms`. This script therefore calls the ",
        "**real** `stage1_eligibility`, `stage2_activity`, `stage3_coherence`, and `stage4_routing` ",
        "on a `MemoryStore` whose klines are the fetched history — it does not reimplement ranking ",
        "or pattern logic.",
        "",
        "Live Stages 2–4 read `STORE.activity` (and Redis weight ZSETs). Historical reconstruction ",
        "uses the memory fallback of `_weight_ranking` (redis=None). Deals, OI, depth, and session ",
        "RVOL rings are empty, so activity coverage is **PARTIAL** (price/vol/volume components ",
        "only). Stage 2 `min_activity_score` / `min_weight` stay `None`, matching `run_funnel` ",
        "defaults — narrowing is top_k by vol-expansion weight, then coherent patterns ",
        f"`{', '.join(DEFAULT_COHERENT_PATTERNS)}`, then catalog `direction`/`kind` routing.",
        "",
        "Stage 1 historically is **not** the live Redis-trimmed admitted set ",
        "(`redis_cache_max_activity_symbols`). It is “symbols we fetched and that ",
        "`refresh_activity` scored.” That is disclosed as a universe proxy, not identity.",
        "",
        "### 2. Historical kline depth (this run, this exchange)",
        "",
        "Ourbit contract kline pulls have no pagination here (same as `continuation_research.py`). ",
        "Depth is whatever one `GET /contract/kline/{symbol}` returns.",
        "",
        *depth_md,
        "",
        f"Replay primary TF: `{args.timeframe}` (`{PRIMARY_IV}`). Window: {window.get('startIso')} → ",
        f"{window.get('endIso')} ({window.get('primaryBars')} primary bars after warmup clamp).",
        "",
        "### 3. Harness reuse (`scripts/continuation_research.py`)",
        "",
        "**Reused:** `OurbitClient` + `Klines.from_api` + `online_scope(\"research_klines\")` fetch ",
        "loop (extended to all `ACTIVITY_TFS` intervals, not just entry+HTF).",
        "",
        "**Not reused:** `run_backtest`, `param_sweep`, `ablation`, `walk_forward`. Those are a ",
        "single-strategy parameter study. This comparison must use the shared replay clock and ",
        "`evaluate_all` inside `ReplaySession` so Arm A and Arm B cannot drift from live Stage 5.",
        "",
        "Walk-forward splits are optional robustness, not the A vs B question. They were left out ",
        "so the sample is not sliced even thinner.",
        "",
        "## Methodology",
        "",
        "1. Universe: "
        + (
            f"top {len(symbols)} `_USDT` by live `amount24` (ticker dump N={ticker_n})."
            if args.top_n
            else f"explicit `--symbols` ({len(symbols)}). Live ticker dump N={ticker_n}."
        ),
        "2. Arm B: for every symbol × catalog strategy, `create_session` → `ReplaySession.run()`. ",
        "Closed paper trades are the baseline. Same fee/slippage/capital as the replay defaults.",
        "3. Funnel snapshots: every `--stride` closed primary bars, reconstruct Stages 1–4 at that ",
        f"virtual clock (`top_k={args.top_k}`, stride={args.stride}, lookback snaps=",
        f"{args.funnel_lookback_snaps}). Membership is cached. Lookback warms `activity_history` ",
        "before the first replay bar so Stage 3 is not an artifact of a cold start.",
        "4. Arm A: Arm B trades whose `(symbol, strategyId)` is in the Stage-4 pair set at the ",
        "last snapshot with `ts <= entryTime`. Equivalent to “Stage 5 would not have been asked ",
        "to evaluate this pair.” Replay is not re-run on a smaller symbol list (that would freeze ",
        "membership at t0 and leak look-ahead if t0 were the sample end).",
        "",
        f"Strategies: `{', '.join(args.strategy_ids)}`.",
        "",
        "## Sample sizes",
        "",
        "| arm | N trades | wins | losses | symbols with trades | coverage |",
        "|---|---:|---:|---:|---:|---|",
        f"| B ungated replay | {arm_b['n']} | {arm_b['wins']} | {arm_b['losses']} | {arm_b['symbols']} | `{arm_b['coverage']}` |",
        f"| A funnel-at-entry | {arm_a['n']} | {arm_a['wins']} | {arm_a['losses']} | {arm_a['symbols']} | `{arm_a['coverage']}` |",
        "",
        f"Unattributed (entry before first funnel snapshot): **{unattributed}** (excluded from Arm A, kept in Arm B).",
        "",
        "### Strategy mix",
        "",
        "| strategy | Arm B | Arm A |",
        "|---|---:|---:|",
    ]
    sids = sorted(set(arm_b["strategies"]) | set(arm_a["strategies"]))
    for sid in sids:
        lines.append(f"| `{sid}` | {arm_b['strategies'].get(sid, 0)} | {arm_a['strategies'].get(sid, 0)} |")
    lines += [
        "",
        "## Expectancy / win-rate",
        "",
        "| metric | Arm B (ungated) | Arm A (Stages 1–4 then gate) |",
        "|---|---:|---:|",
        f"| win-rate | {_fmt(arm_b['winRate'])} | {_fmt(arm_a['winRate'])} |",
        f"| expectancy (net PnL / trade) | {_fmt(arm_b['expectancy'], 6)} | {_fmt(arm_a['expectancy'], 6)} |",
        f"| average R | {_fmt(arm_b['averageR'])} | {_fmt(arm_a['averageR'])} |",
        f"| sum net PnL | {_fmt(arm_b['netPnl'], 6)} | {_fmt(arm_a['netPnl'], 6)} |",
        "",
        "Expectancy is **per closed trade**, equal-weighted across symbols. It is not portfolio ",
        "compounding and not live slippage. `coverage: PARTIAL` means do not quote these as a ",
        "validated edge.",
        "",
        "## Funnel width on the snapshot grid",
        "",
        f"Snapshots: **{len(snapshots)}**. Mean survivors: Stage1 `{avg('eligible')}`, "
        f"Stage2 `{avg('stage2')}`, Stage3 `{avg('stage3')}`, Stage4 `{avg('stage4')}`, "
        f"symbol×strategy pairs `{avg('pairCount')}`.",
        "",
        "If Stage 2 ≈ Stage 1, `top_k` did not bind (universe smaller than "
        f"{args.top_k}). Stage 3/4 are then the only pre-filters being tested.",
        "",
        "## Caveats",
        "",
        "- Universe is a **live** notional ranking (or a hand list), not the historical admitted set.",
        "- Activity/vol-expansion reconstruction lacks tape, OI, and depth; weight ranking is kline-only.",
        "- Funnel membership is sampled every "
        f"{args.stride} primary bars, not every bar the live funnel could refresh.",
        "- Replay `build_snapshot` is called with `intel=None` (same as `ReplaySession._snapshot`): ",
        "no live spread/liquidity/BTC overlay.",
        "- Small N: one losing continuation trade can dominate expectancy.",
        "- Anti-drift: funnel engine, `evaluate_all`, and replay were not modified for this study.",
        "",
        "## How to re-run",
        "",
        "```",
        "PYTHONPATH=apps/api python scripts/funnel_vs_baseline.py --dry-run",
        f"PYTHONPATH=apps/api python scripts/funnel_vs_baseline.py --top-n {args.top_n or 20}",
        "```",
        "",
        f"Last runtime on this machine: **{runtime_s:.1f}s**.",
        "",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {path}")


async def async_main(args: argparse.Namespace) -> int:
    t0 = time.perf_counter()
    settings = Settings()
    client = OurbitClient(settings)
    strategy_ids = args.strategy_ids
    ticker_n = 0
    try:
        tickers = await fetch_tickers(client)
        ticker_n = len(tickers)
        print(f"ticker dump: {ticker_n} _USDT rows")
        if args.symbols:
            symbols = [s.strip().upper() for s in args.symbols.split(",") if s.strip()]
        else:
            n = args.top_n or (3 if args.dry_run else 20)
            symbols = [str(r["symbol"]).upper() for r in tickers[:n]]
        if args.dry_run and not args.symbols:
            symbols = symbols[:3]
        fetched = await fetch_klines(client, symbols)
    finally:
        await client.aclose()

    symbols = [s for s in symbols if s in fetched]
    if not symbols:
        print("no symbols with primary klines")
        return 1
    print(f"usable symbols: {len(symbols)} → {', '.join(symbols)}")

    depth = [_depth_row(fetched, iv) for iv in ACTIVITY_INTERVALS]
    for row in depth:
        print(
            f"  depth {row['interval']}: n={row['symbols']} bars {row['minBars']}–{row['maxBars']} "
            f"(median {row['medianBars']}, ~{row['medianSpanDays']}d)"
        )

    store = load_store(fetched)
    clock = fetched[symbols[0]][PRIMARY_IV]
    max_bars = args.max_primary_bars
    if args.dry_run and max_bars <= 0:
        max_bars = 400
    start_ts = None
    end_ts = None
    if max_bars > 0 and len(clock.time) > max_bars:
        start_ts = to_ms(clock.time[-max_bars])
    if start_ts is not None:
        start_i = next((i for i, t in enumerate(clock.time) if to_ms(t) >= start_ts), 0)
    else:
        start_i = 0
    end_i = len(clock.time) - 1
    stride = args.stride
    if args.dry_run and stride == DEFAULT_STRIDE:
        stride = 48
    step = bar_ms(clock)
    # Score the funnel before the replay window so activity_history / patterns exist
    # at the first fill (live ingest is a rolling ring; a cold start at t0 yields s3=0).
    lookback = max(0, int(args.funnel_lookback_snaps) * stride)
    funnel_start_i = max(0, start_i - lookback)
    grid_ts = [to_ms(clock.time[i]) + step for i in range(funnel_start_i, end_i, stride)]
    print(f"funnel snapshots: {len(grid_ts)} (stride={stride})")

    snapshots: list[dict[str, Any]] = []
    for j, ts in enumerate(grid_ts):
        snap = await reconstruct_stage4(
            store, symbols, ts, timeframe=args.timeframe, top_k=args.top_k
        )
        snapshots.append(snap)
        if j == 0 or j + 1 == len(grid_ts) or (j + 1) % 10 == 0:
            print(
                f"  snap {j + 1}/{len(grid_ts)} s1={snap['eligible']} s2={snap['stage2']} "
                f"s3={snap['stage3']} s4={snap['stage4']} pairs={snap['pairCount']}"
            )

    print("running ReplaySession (Arm B) ...")
    trades_b = replay_all(
        store,
        symbols,
        strategy_ids,
        timeframe=args.timeframe,
        start_ts=start_ts,
        end_ts=end_ts,
    )
    trades_a: list[dict[str, Any]] = []
    unattributed = 0
    for t in trades_b:
        entry = float(t.get("entryTime") or 0.0)
        entry_ms = int(entry * 1000.0) if entry < 10**12 else int(entry)
        pairs = lookup_pairs(snapshots, entry_ms)
        if pairs is None:
            unattributed += 1
            continue
        key = (str(t.get("symbol")), str(t.get("strategyId")))
        if key in pairs:
            trades_a.append(t)

    arm_a = _summarize(trades_a)
    arm_b = _summarize(trades_b)
    code, note = verdict(arm_a, arm_b)
    runtime_s = time.perf_counter() - t0
    window = {
        "startIso": datetime.fromtimestamp(
            (start_ts or to_ms(clock.time[0])) / 1000.0, tz=timezone.utc
        ).isoformat(),
        "endIso": datetime.fromtimestamp(to_ms(clock.time[end_i]) / 1000.0, tz=timezone.utc).isoformat(),
        "primaryBars": (end_i - start_i + 1),
    }
    print(
        f"Arm B N={arm_b['n']} wr={arm_b['winRate']} exp={arm_b['expectancy']} | "
        f"Arm A N={arm_a['n']} wr={arm_a['winRate']} exp={arm_a['expectancy']} | "
        f"{code} | {runtime_s:.1f}s"
    )

    write_report(
        Path(args.report),
        args=args,
        symbols=symbols,
        ticker_n=ticker_n,
        depth=depth,
        snapshots=snapshots,
        arm_a=arm_a,
        arm_b=arm_b,
        unattributed=unattributed,
        runtime_s=runtime_s,
        window=window,
        code=code,
        note=note,
    )
    if args.json_out:
        payload = {
            "verdict": code,
            "armA": arm_a,
            "armB": arm_b,
            "unattributed": unattributed,
            "runtimeS": runtime_s,
            "symbols": symbols,
            "depth": depth,
            "funnelWidth": [
                {k: v for k, v in s.items() if k != "pairs"} for s in snapshots
            ],
        }
        Path(args.json_out).write_bytes(orjson.dumps(payload, option=orjson.OPT_INDENT_2))
    return 0


DEFAULT_STRIDE = 32


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--symbols", default="", help="Comma list. Overrides --top-n.")
    ap.add_argument("--top-n", type=int, default=0, help="Top N _USDT by live amount24.")
    ap.add_argument("--dry-run", action="store_true", help="3 symbols, ~400 primary bars, stride 48.")
    ap.add_argument("--timeframe", default=PRIMARY_TF)
    ap.add_argument("--top-k", type=int, default=DEFAULT_TOP_K)
    ap.add_argument("--stride", type=int, default=DEFAULT_STRIDE, help="Primary bars between funnel snapshots.")
    ap.add_argument(
        "--funnel-lookback-snaps",
        type=int,
        default=16,
        help="Stage 1–4 snapshots before replay start, to warm activity history.",
    )
    ap.add_argument("--max-primary-bars", type=int, default=0, help="0 = full fetched primary series.")
    ap.add_argument("--strategies", default=",".join(STRATEGIES.keys()))
    ap.add_argument(
        "--report",
        default=str(ROOT / "docs/working-memory/funnel-vs-baseline-2026-09-04.md"),
    )
    ap.add_argument("--json-out", default="")
    args = ap.parse_args()
    args.strategy_ids = [s.strip() for s in args.strategies.split(",") if s.strip()]
    unknown = [s for s in args.strategy_ids if s not in STRATEGIES]
    if unknown:
        print(f"unknown strategies: {unknown}")
        return 2
    return asyncio.run(async_main(args))


if __name__ == "__main__":
    raise SystemExit(main())
