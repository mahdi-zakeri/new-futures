# Multi-timeframe analysis

**Status:** IMPLEMENTED for alignment + continuation strategy. Look-ahead protection IMPLEMENTED on replay/activity.

## Roles

| Role | Typical TF | Code |
|------|------------|------|
| LTF / entry | 15m default | `entry_tf`, strategy `timeframe` |
| Confirmation | 1h | `confirmation_timeframe` |
| HTF | 4h | continuation `htf` |
| Trigger | 5m | continuation `trigger_tf` |

`analyze_timeframes` walks mapped intervals present in the kline dict.

## Alignment

- `perTimeframe`: TREND_UP / TREND_DOWN / RANGE per TF
- `alignmentScore`, `bias` UP/DOWN
- Carried values: close, EMA21/50/200, EMA_slope, RSI, RSI_slope, ATR, relative_volume

Continuation strategy requires HTF + entry TF + trigger agreement (config).

## Which candle exists at time T

Bar `time[i]` is **open**. The bar is knowable at `open + duration` (`bar_close_ms`).

`completed_count(kl, ts_ms)` = number of leading bars with close ≤ T.  
`slice_completed` / `head` drop the rest.

**Live eval** may still run `compute_features` on a series that includes a forming last bar (known difference vs replay). Activity refresh slices closed bars.

## Missing

Named “volume alignment” / “regime alignment” objects beyond using the same tags on each TF. Activity patterns (SUSTAINED, etc.) are the MTF activity view.
