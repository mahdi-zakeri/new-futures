# Backtest realism audit

**Date:** 2026-08-30  
**Engine:** `apps/api/app/trading/backtest.py` (`run_backtest`)  
**API:** `POST /api/v1/trading/backtests` (`apps/api/app/api/trading.py`)  
**UI:** `apps/web/app/backtests/[id]/page.tsx`  
**Assumptions version after this work:** `2`  
**Prior stored results:** no `assumptionsVersion` (treat as `1`). Not recomputed.

This document was written from the code **before** gap-closing changes, then updated with **Resolved** as each fix landed. Result **values** change under the same strategy inputs; the API shape stays additive (`assumptionsVersion`).

Ourbit interval: 8h funding (`collectCycle` on `GET /api/v1/contract/funding_rate/{symbol}`; docs/ourbit-api-analysis.md). Base-tier (VIP 0) futures fees from [Ourbit support](https://www.ourbit.com/support/articles/17827791511088): **maker 0.02% / taker 0.05%**. VIP discounts are out of scope.

---

## Checklist

### 1. Trading fees — PARTIAL → Resolved (v2)

**Before:** One flat `fee` (default **4 bps**) on entry and exit, same for maker and taker. Applied as `notional * fee` (`backtest.py` `run_backtest` args, `fee_in` / `exit_fee`). No Ourbit VIP-0 split. Docs (`docs/backtesting/transaction-costs.md`) called this “taker-like 4 bps”.

**Materiality (levered perps):** High. Round-trip 8 bps vs VIP-0 taker+taker 10 bps plus a maker TP understates costs on frequent entries; treating TP as taker overstates. At 10x, fee drag is 10× vs spot on the same price move.

**v2:** Config-driven `maker_fee` / `taker_fee` (defaults 0.0002 / 0.0005). Entry, stop, liquidation, and EOD are taker; take-profit is maker. Legacy `fee=` still forces both sides (existing tests).

---

### 2. Funding rate accrual — MISSING (highest materiality) → Resolved (v2)

**Before:**

- REST exists: `OurbitClient.funding_rate` / `funding_history` (`apps/api/app/ourbit/rest.py`). On-demand `GET /markets/{symbol}/funding` (`api/v1.py`). **Not ingested** into STORE; worker never cached history (`docs/market/market-data.md`, `docs/market/funding.md`).
- Simulation: `funding_per_8h` default **0.0**. If set: `if pos and funding_per_8h and i % 8 == 0` — **bar-index modulo**, not wall-clock 8h. On Min15 that is every **2 hours**. Lump `abs(qty*px)*rate` deducted at exit; **not signed by side** (long and short both pay).

**Materiality:** Highest for multi-day perpetual holds. Typical |rate| 1–10 bps per 8h; a week is several funding prints. Unsigned lump + wrong interval can flip sign vs live.

**v2:** Worker ingest `ingest_funding` → `STORE.funding_history` (Redis `intel:trading`). Prefetch before the sim loop (no per-trade HTTP). Accrue at `settleTime` falling inside the bar, cashflow `long pays when rate > 0`. Constant `funding_per_8h` only as fallback at 00:00/08:00/16:00 UTC when history is empty.

---

### 3. Slippage / fill realism — PARTIAL → Resolved (v2)

**Before:** Config `slippage=0.0002` (2 bps). Entry at **same-bar close** ± slip (`fill_px = px * (1±slippage)`). No limit-touch on entry. Exits: `resolve_bar_exit` (`lifecycle_hits.py`) **does** test SL/TP vs bar high/low, `ambiguity_policy="CONSERVATIVE"`, `gap_fill_mode="level"`. Then another slip haircut in `close_pos`.

**Materiality:** Medium–high. Perfect close fills overstate fill quality on alts. Exit H/L checks were already the right idea.

**v2:** Default **8 bps** (0.0008). Mid of the requested 5–10 bps band: liquid BTC/ETH often 1–3 bps; many Ourbit alts 5–15 bps. Adverse direction on open and close. Entry is next-bar **open** (see item 4), not same-bar close. Per-symbol liquidity tiers not wired (admission gate is off by default).

---

### 4. Look-ahead bias — GAP → Resolved (v2)

**Before:** `window = _kl_slice(kl, i + 1)` includes bar `i` fully; `px = window.close[-1]`; `evaluate_all(snap)` then fills at that close. `mtf.slice_completed` exists for replay and is **not** used here. `docs/backtesting/execution-model.md` claimed “no lookahead” while using `klines[:i+1]` as both decision and fill — that is look-ahead if the strategy uses that bar’s close.

**Materiality:** High. Breakout-on-close strategies get the close they could not have traded.

**v2:** Features/MTF on **completed** bars `[:i]` (`slice_completed` for extra TFs). Fill at bar `i` **open** ± slip. No same-bar re-entry after an exit. Exits still use bar `i` H/L.

---

### 5. Survivorship bias — PARTIAL (low for this engine)

**Before:** One symbol per run. Universe = klines already in STORE. No listing/delist metadata on the backtest path. `STORE.contracts` had leverage fields only (prior vol-expansion work), not `createTime`.

**Materiality:** Low for a user-picked symbol with its own history; high if this engine were used as a universe scanner (it is not).

**v2:** If contract `createTime` is present, bars before listing are skipped. Otherwise the kline start remains the listing proxy. **Not** a full delist/survivorship database — that would be a new dataset we do not have.

**Status:** Partially resolved; residual risk accepted.

---

### 6. Data quality / gaps — MISSING → Resolved (v2)

**Before:** `_kl_slice` is a raw prefix. No interpolation (good) and no gap flag (bad). Missing ingest bars become uneven time with silent skip.

**Materiality:** Medium. A 4h hole on Min15 looks like a jump; a stop can fill through a gap at the stop level (`gap_fill_mode="level"`) which is conservative, but new entries on the first bar after a hole used a close that was never sequential.

**v2:** If `Δt > 1.5 × bar_ms`, count a gap and **do not open** on that bar. Prices are never interpolated. Result includes `dataGaps`.

---

### 7. Leverage / margin / liquidation — MISSING → Resolved (v2)

**Before:** `geometry` sizes as `(initial_capital * max_risk_per_trade) / stop_distance`. No liquidation price, no maintenance margin. LONG reserved full notional (de facto 1x). SHORT did **not** reserve notional (`cash += gross` only) — equity could go arbitrarily negative if price ran.

**Materiality:** Highest for shorts and any implied leverage. A 10x perp that is simulated as unlevered 1x long understates liquidation risk.

**v2:** Isolated-margin: `margin = notional / leverage` (default 10x, capped by `maxLeverage` when known). Maintenance **0.5%**. Liquidation if bar H/L crosses `liq_price`; fill at liq with taker+slip; `cash = max(0, …)`. Equity cannot print below 0 after a liq.

---

### 8. Sizing precision — MISSING → Resolved (v2)

**Before:** `positionSize` rounded to 6 decimals. No `minVol` / `volUnit` / `priceUnit` / min notional.

**Materiality:** Low–medium on BTC; high on high-tick alts (dust sizes that would reject live).

**v2:** Quantize to `volUnit` / `volScale`, reject below `minVol` or min notional when `STORE.contracts` (extended specs) has them. Tests without specs keep 6-decimal floor.

---

### 9. Multi-position capital allocation — already correct (single slot) + sizing fix

**Before:** `pos: dict | None`. Opens only `if pos is None`. **The classic “each leg sizes off full equity independently” bug does not exist** — this engine cannot hold two positions.

**Sibling bug (fixed):** `geometry()` always used `RiskConfig.initial_capital`, not current equity. After a drawdown, size was still computed on starting capital, gated only by `notional < cash * 0.95`.

**v2:** Still one position per run (do not invent multi-symbol concurrency). Size against **current equity**. `allocatable_notional(equity, reserved, max_total_exposure, max_symbol_exposure)` is the shared cap; unit test allocates two hypothetical legs and asserts `sum(notional) ≤ equity * max_total_exposure`.

**Status:** Classic multi-position bug was **not present**. Capital-vs-current-equity and the allocator helper are Resolved.

---

### 10. Determinism / reproducibility — PARTIAL → Resolved (v2)

**Before:** No RNG (good). Bar time via `_dt`. Default `news_enabled=True` pulled `snapshot_news(STORE, …)` — **live STORE** at request time. `createdAt` / uuid are metadata only.

**Materiality:** Medium. Same candles + different news cache ⇒ different signals.

**v2:** `news_enabled` default **False**. Funding and contract spec are arguments into `run_backtest` (pre-fetched). Pure kline path is deterministic. Two runs of the same inputs match.

---

## Already correct (do not “fix”)

| Item | What was already right |
|------|------------------------|
| 9 (concurrency) | Single `pos`; cannot double-count full equity across two opens |
| 3 (exits) | `resolve_bar_exit` H/L + conservative ambiguity |
| 6 (interpolation) | Never invented OHLC |
| 10 (RNG) | No unseeded random in the loop |
| Write path | No exchange orders; paper/sim only |

---

## Defaults chosen (v2)

| Parameter | Value | Why |
|-----------|-------|-----|
| Maker fee | 0.0002 | Ourbit VIP 0 |
| Taker fee | 0.0005 | Ourbit VIP 0 |
| Slippage | 0.0008 (8 bps) | Conservative liquid-perp haircut; not per-symbol yet |
| Funding interval | 8h | Exchange `collectCycle` / docs |
| Leverage | 10 | Typical research default; capped by contract `maxLeverage` |
| Maintenance margin | 0.005 | Isolated approximation |
| `assumptionsVersion` | `2` | Distinguishes from unlabeled v1 rows |

---

## Breaking change (values, not shape)

All **new** backtest result numbers differ from v1 for the same strategy + candles: next-bar fill, VIP-0 maker/taker, 8 bps slip, funding, margin/liq, size-on-equity. Old `STORE.backtests` rows are left as stored. Missing `assumptionsVersion` ⇒ v1.

---

## Regression scenario (frozen before implementation)

Strategy `mtf_trend_continuation`, klines = `tests/test_continuation.py::_cycles(12)`, `fee=0.0004`, `slippage=0.0002`, `news_enabled=False`, `flow_enabled=False`.

### v1 (captured 2026-08-30, before engine changes)

| Metric | Value |
|--------|-------|
| trades | 2 |
| final_equity | 10147.76448846 |
| total_return | 0.0147764488 |
| fees | 2.76103878 |
| slippage_paid | 0.70545334 |
| funding | 0.0 |
| max_drawdown | 0.0022113153 |
| trade net PnL | +148.169314, −0.404826 |

Equity samples (curve index → equity): `0→10000`, `152→9991.97270944`, `171→10019.68249089`, `209→10072.94481066`, `285→10148.74621321` (last bar still open vs `final_equity` after EOD close).

v2 numbers are filled in after the engine change (see **Regression after** below).

---

### v2 (after engine change, same inputs)

| Metric | Value |
|--------|-------|
| trades | 2 |
| final_equity | 10127.29438805 |
| total_return | 0.0127294388 |
| fees | 2.46722497 |
| slippage_paid | 0.62990839 |
| funding | 0.0 |
| max_drawdown | 0.001908859 |
| trade net PnL | +127.670485, −0.376097 |
| exits | take_profit, eod |

Equity samples: `0→10000`, `152→9993.08326369`, `171→10016.95947075`, `209→10062.85309058`, `285→10128.20644289`.

**Delta vs v1:** final equity **−20.47 USDT** (−0.20% of capital) on this short fixture. Look-ahead removal + isolated margin (10x, size-on-cash / 15% symbol cap) + next-bar open fill. Funding stayed 0 because no history was passed and `funding_per_8h=0`. Same trade count; PnL is more conservative.

**v2 sizing note:** `geometry` now sizes off current cash and `allocatable_notional` caps at `max_symbol_exposure` (15%) / `max_total_exposure` (60%). v1 allowed notional up to 95% of cash. That is a large conservatism even before fees.



---

## Implementation notes

- No new database. Funding history lives in `STORE.funding_history` and Redis `intel:trading`.
- No LLM in the engine. No Ourbit writes.
- Batch/on-demand: history is ingested on a timer or prefetched once per `create_backtest`, never inside the bar loop.
