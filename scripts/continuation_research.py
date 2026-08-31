#!/usr/bin/env python
"""BASELINE_V1 research runner for mtf_trend_continuation.

Fetches Ourbit klines for the given symbols and prints a markdown report:
baseline metrics, one-parameter sweeps (look for plateaus), walk-forward robustness,
and the mandatory feature-group ablation.

Everything here is deterministic and rule-based. Historical numbers describe these
bars only; they are not an expectation of future profit.

    python scripts/continuation_research.py --symbols BTC_USDT,ETH_USDT,SOL_USDT
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "api"))

from app.analytics.engine import Klines  # noqa: E402
from app.config import Settings  # noqa: E402
from app.online.scope import online_scope
from app.ourbit.rest import OurbitClient  # noqa: E402
from app.trading.backtest import (  # noqa: E402
    CONTINUATION_GRID,
    ablation,
    param_sweep,
    run_backtest,
    walk_forward,
)
from app.trading.features import TF_MAP  # noqa: E402
from app.trading.risk import RiskConfig  # noqa: E402

STRATEGY = "mtf_trend_continuation"
CONTEXT_INTERVALS = ("Min60", "Hour4", "Day1")


async def fetch_all(symbols: list[str], timeframe: str) -> dict[str, tuple[Klines, dict[str, Klines]]]:
    """One client for every symbol. Missing higher timeframes fail the gate, never guess a trend."""
    entry_iv = TF_MAP.get(timeframe, "Min15")
    client = OurbitClient(Settings())
    out: dict[str, tuple[Klines, dict[str, Klines]]] = {}
    try:
        for symbol in symbols:
            print(f"fetching {symbol} ...")
            try:
                with online_scope("research_klines", data_type="candles", symbol=symbol, timeframe=entry_iv, refresh="on_demand"):
                    raw = await client.kline(symbol, entry_iv)
            except Exception as exc:  # noqa: BLE001
                print(f"  ! skipping {symbol}: {type(exc).__name__} {exc}")
                continue
            entry = Klines.from_api(entry_iv, raw if isinstance(raw, dict) else {})
            extra: dict[str, Klines] = {}
            for iv in CONTEXT_INTERVALS:
                if iv == entry_iv:
                    continue
                try:
                    with online_scope("research_klines", data_type="candles", symbol=symbol, timeframe=iv, refresh="on_demand"):
                        other = await client.kline(symbol, iv)
                    extra[iv] = Klines.from_api(iv, other if isinstance(other, dict) else {})
                except Exception as exc:  # noqa: BLE001
                    print(f"  ! {symbol} {iv} unavailable ({type(exc).__name__}); higher-TF gates fail closed")
            out[symbol] = (entry, extra)
    finally:
        await client.aclose()
    return out


def table(title: str, rows: list[dict[str, object]], columns: list[str]) -> str:
    out = [f"\n### {title}\n", "| " + " | ".join(columns) + " |", "|" + "---|" * len(columns)]
    for r in rows:
        cells = []
        for c in columns:
            val = r.get(c)
            cells.append(f"{val:.4f}" if isinstance(val, float) else str(val))
        out.append("| " + " | ".join(cells) + " |")
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbols", default="BTC_USDT,ETH_USDT,SOL_USDT")
    ap.add_argument("--timeframe", default="15m")
    ap.add_argument("--capital", type=float, default=10_000.0)
    ap.add_argument("--fee", type=float, default=0.0004)
    ap.add_argument("--slippage", type=float, default=0.0002)
    ap.add_argument("--skip-sweep", action="store_true")
    ap.add_argument("--json-out", default="")
    args = ap.parse_args()

    report: dict[str, object] = {"strategy": STRATEGY, "timeframe": args.timeframe, "symbols": {}}
    lines = [f"# {STRATEGY} BASELINE_V1 — {args.timeframe}", "", "Historical metrics only. Not a forecast."]

    symbols = [s.strip().upper() for s in args.symbols.split(",") if s.strip()]
    fetched = asyncio.run(fetch_all(symbols, args.timeframe))

    for symbol, (kl, extra) in fetched.items():
        if len(kl.close) < 120:
            print(f"  ! skipping {symbol}: only {len(kl.close)} bars")
            continue
        shared = dict(
            cfg=RiskConfig(initial_capital=args.capital),
            fee=args.fee,
            slippage=args.slippage,
            extra_klines=extra,
            timeframe=args.timeframe,
        )
        base = run_backtest(symbol=symbol, kl=kl, strategy_id=STRATEGY, **shared)
        abl = ablation(symbol, kl, STRATEGY, **shared)
        wf = walk_forward(symbol, kl, STRATEGY, fee=args.fee, slippage=args.slippage)
        sweep = [] if args.skip_sweep else param_sweep(symbol, kl, STRATEGY, CONTINUATION_GRID, **shared)

        report["symbols"][symbol] = {"baseline": {k: base[k] for k in (
            "number_of_trades", "win_rate", "profit_factor", "expectancy",
            "total_return", "max_drawdown", "sharpe",
        )}, "by_session": base["by_session"], "by_regime": base["by_regime"],
            "ablation": abl["runs"], "walk_forward": wf, "sweep": sweep}

        lines.append(f"\n## {symbol} ({len(kl.close)} bars)")
        lines.append(
            f"\ntrades {base['number_of_trades']} · win rate {base['win_rate']:.2%} · PF {base['profit_factor']:.2f} "
            f"· expectancy {base['expectancy']:.2f} · return {base['total_return']:.2%} "
            f"· max DD {base['max_drawdown']:.2%} · Sharpe {base['sharpe']:.2f}"
        )
        lines.append(
            f"\nwalk-forward: {wf['robustness']} (IS mean {wf['is_mean']:.2%}, OOS mean {wf['oos_mean']:.2%})"
        )
        lines.append(
            table(
                "Ablation (feature-group contribution)",
                [{"run": k, **v} for k, v in abl["runs"].items()],
                ["run", "trades", "win_rate", "profit_factor", "expectancy", "max_drawdown", "sharpe"],
            )
        )
        seg = [{"segment": k, **v} for k, v in base["by_session"].items()]
        seg += [{"segment": k, **v} for k, v in base["by_regime"].items()]
        lines.append(table("By session and regime", seg, ["segment", "count", "winRate", "net"]))
        if sweep:
            lines.append(
                table(
                    "One-parameter sweep (prefer plateaus over single peaks)",
                    sweep,
                    ["parameter", "value", "trades", "win_rate", "profit_factor", "total_return", "max_drawdown"],
                )
            )

    text = "\n".join(lines)
    print(text)
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(report, indent=2))
        print(f"\nwrote {args.json_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
