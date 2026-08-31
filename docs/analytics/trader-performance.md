# Trader Performance & Risk Intelligence — Architecture

**Status:** Paper + **live read-only** Ourbit `history_positions` (execution still denied).

## A. Current architecture

| Layer | Reality |
|-------|---------|
| Market data | Worker → Redis → API `STORE` |
| Signals | Rule strategies + lifecycle (MFE/MAE/R) |
| Fills | **Paper** (`paper.py`) + **live closed history** (read-only); live order writes denied |
| Exchange positions/orders | Read-only GET (`history_positions`, `assets`) |
| Hot state | In-memory `STORE.paper` / `live_closed_trades` + Redis `intel:trading` |
| Postgres | Schema for `paper_positions` / outcomes; runtime still memory-first |
| Existing analytics | `lifecycle_analytics`, backtest/replay metrics, `/portfolio` (thin) |

## B. Reuse (do not duplicate)

- `RiskConfig` — risk thresholds (`risk.py`)
- `lifecycle_hits.r_multiple`, MFE/MAE on positions
- `lifecycle_analytics.summarize_signals` / `position_performance`
- `paper.empty_book` / closed list shape
- `AnalyticBars`, KPI CSS, `PriceChart` for trade detail later
- Auth `require_user`, Redis hydrate pattern

## C. Data flow

```
source=paper → STORE.paper.closed + signals
source=live  → Ourbit history_positions (read-only) → STORE.live_closed_trades
        ↓
ClosedTrade normalize (paper | ourbit_live)
        ↓
performance engine (pure functions)
        ↓
GET /api/v1/trading/performance*?source=paper|live&refresh=
        ↓
/performance UI (Live account | Paper toggle)
```

Live Net PnL is from closed-position history, not full exchange UI parity. Stop/MFE/MAE often missing → LOW confidence. Incomplete pagination → ROI estimate uses equity − Σnet.

## D. Database

No mandatory migration for Phase 1–6. Computation is in-process from `STORE`.

Future (Phase 8): persist `performance_snapshots`, `risk_alerts` for history across restarts.

## E. Analytics engine

Package: `app/trading/performance/`

| Module | Role |
|--------|------|
| `closed.py` | Normalize paper/signal → `ClosedTrade` |
| `metrics.py` | Win rate, PF, expectancy, Sharpe/Sortino/Calmar, streaks |
| `drawdown.py` | Equity series, HWM, DD curve, deepest DDs |
| `rr.py` | Planned vs realized R, buckets |
| `behavior.py` | Revenge/overtrade/cut-winners/hold-losers (neutral language) |
| `quality.py` | Analytical trade quality 0–100 |
| `scorecard.py` | Category scores |
| `alerts.py` | Deduped severity alerts vs `RiskConfig` + trader config |
| `insights.py` | Evidence-backed recommendations + sample size |
| `ourbit_live.py` | Read-only history → ClosedTrade + equity estimate |
| `engine.py` | `build_performance_snapshot(store, cfg, source=…)` |

## F. Risk alerts

Severities: `INFO` | `WARNING` | `HIGH` | `CRITICAL`  
Fields: title, explanation, value, threshold, sampleSize, action, status=`ACTIVE`  
Dedupe key = `(kind, symbol|NONE)` — one active alert per kind.

## G. Dashboard UX (`/performance`)

Sections: Overview → Alerts → PnL/Equity → Risk/RR → Behavior → Symbols → Time → Scorecard → Trade explorer → Improve.

## H. Phases

1. Normalize closed trades ✅  
2. Core metrics + equity/DD ✅  
3. R:R + quality ✅  
4. Behavior ✅  
5. Alerts ✅  
6. Insights + scorecard ✅  
7. Dashboard UI ✅  
8. Later: PG snapshots, live fill reconstruction, ClickHouse aggregates  

## I. Risks

- Empty paper book → honest empty metrics + data-quality flag  
- Small n → `minSample` gates on rankings/insights  
- Paper ≠ live — UI **Live account / Paper** toggle; live label says history_positions  
- Live R:R/MFE often N/A (exchange history lacks stops)  
- Restart loses live cache until next sync (45s TTL / Refresh)  

## J. Blockers

Live **order write** remains denied. Live performance uses read-only history only (requires API keys + `online` account scope).
