# Recent Changes

> Rolling window of last 10 significant changes. Oldest entries removed when full.

## 1. Pattern discovery from the web UI
- **Date**: 2026-09-04
- **Author**: agent
- **Files**: `apps/api/app/trading/pattern_discovery_jobs.py`, `apps/api/app/api/trading.py`, `apps/web/app/discovery/page.tsx`, `apps/web/lib/ui/AppHeader.tsx`, `apps/api/tests/test_pattern_discovery_jobs.py`, `apps/api/Dockerfile`, `docker-compose.yml`
- **What**: POST launches `scripts/pattern_discovery.py` as a subprocess (not on the API event loop). File-backed RUNNING/DONE/FAILED; 409 if a run is already in progress. UI polls and Promote POSTs one candidate to `/strategies`. CLI unchanged.

## 1. Pattern discovery from the web UI
- **Date**: 2026-09-04
- **Author**: agent
- **Files**: `apps/api/app/trading/pattern_discovery_jobs.py`, `apps/api/app/api/trading.py`, `apps/web/app/discovery/page.tsx`, `apps/web/lib/ui/AppHeader.tsx`, `apps/api/tests/test_pattern_discovery_api.py`
- **What**: POST/GET `/pattern-discovery` launches `scripts/pattern_discovery.py` as a subprocess (one at a time, file-backed status). UI polls then Promote POSTs one payload to `/strategies`. CLI unchanged. No commit.

## 2. Restore /market Vol-Expansion min filters
- **Date**: 2026-09-04
- **Author**: agent
- **Files**: `apps/api/app/trading/market.py`, `apps/api/app/api/trading.py`, `apps/web/app/market/page.tsx`, `apps/api/tests/test_market_board.py`
- **What**: `min_vol_ratio` / `min_volume_ratio` / `min_oi_change` on the unified board, same semantics as `rank_board()` (missing=0, |oiChange|). URL-backed toolbar inputs. No commit.

## 2. Configurable trail ATR timeframe + MTF ATR display
- **Date**: 2026-09-04
- **Author**: agent
- **Files**: `apps/api/app/trading/lifecycle_policy.py`, `apps/api/app/trading/lifecycle.py`, `apps/api/app/trading/vol_expansion/engine.py`, `apps/api/app/trading/strategies.py`, `apps/web/app/vol-expansion/[symbol]/page.tsx`, `docs/trading/exit.md`
- **What**: `trail_atr_timeframe=None` keeps today's snapshot ATR. Set to `4h`/`24h`/… to trail on `perTimeframeValues` ATR (already on the monitoring snap). `atrByTimeframe` on vol-expansion symbol detail. No policy-editing UI yet.

## 2. Vol-expansion scanner ATR% column
- **Date**: 2026-09-04
- **Author**: agent
- **Files**: `apps/api/app/trading/vol_expansion/engine.py`, `apps/api/app/trading/vol_expansion/rank.py`, `apps/api/app/storage/persist.py`, `apps/web/app/vol-expansion/page.tsx`, `apps/api/tests/test_vol_expansion.py`
- **What**: Expose existing `compute_features()` `ATR_percentage` as sortable `atrPercentage`. No new ATR math.

## 2. Vol-expansion sort arrow pending state
- **Date**: 2026-09-04
- **Author**: agent
- **Files**: `apps/web/app/vol-expansion/page.tsx`
- **What**: Sort arrows track applied board order, not the in-flight request. Pending column shows muted `…`; headers ignore clicks until the fetch lands.

## 2. Funnel vs ungated Stage 5 research
- **Date**: 2026-09-04
- **Author**: agent
- **Files**: `scripts/funnel_vs_baseline.py`, `docs/working-memory/funnel-vs-baseline-2026-09-04.md`
- **What**: One-off A/B: Stages 1–4 then real ReplaySession vs ungated replay. Verdict TOO_THIN (Arm B N=3, Arm A N=0). Stage 3 is the binding pre-filter. No app-code change.

## 2. Continuation RANGE-then-trigger archetype
- **Date**: 2026-09-04
- **Author**: agent
- **Files**: `apps/api/app/trading/strategies.py`, `apps/api/tests/test_continuation.py`, `docs/strategies/mtf-trend-continuation.md`
- **What**: `trend_timeframe_regime` (`AGREE_WITH_HTF` default / `RANGE`). Same function, no duplicate. Default output unchanged.

## 2. Dashboard exchange 24h USDT volume
- **Date**: 2026-09-04
- **Author**: agent
- **Files**: `apps/api/app/trading/pipeline.py`, `apps/web/app/dashboard/page.tsx`, `apps/api/tests/test_overview_volume.py`
- **What**: Additive overview fields `totalVolume24hUsdt` / `tickerCount`. Dashboard MetricCard. Same `amount24`/`amount24h` notional. No scoring/gate change.

## 2. Volume features use USDT notional
- **Date**: 2026-09-03
- **Author**: agent
- **Files**: `apps/api/app/trading/features.py`, `apps/api/app/trading/vol_expansion/engine.py`, `apps/api/tests/test_relative_volume_consolidation.py`, `docs/market/market-activity.md`, `docs/market/volatility-expansion.md`, `apps/web/app/vol-expansion/[symbol]/page.tsx`
- **What**: `compute_features()` volume family (`relative_volume` and siblings) now reads `kl.amount` (USDT), fail-closed if amount missing/zero — no `kl.vol` fallback. Thresholds unchanged pending shadow-comparison sign-off. Not committed/merged.

## 2. Duplication audit (Tier 1 dead-code)
- **Date**: 2026-09-03
- **Author**: agent
- **Files**: removed `app/ai/agents.py`, `app/ai/router.py`, `app/ourbit/clients.py`, `app/ourbit/ws.py`, `app/trading/vol_expansion/events.py`, empty `app/models/`; `docs/working-memory/duplication-audit-2026-09-03.md`
- **What**: Zero-reference cleanup only. Tape/chart/AI overlaps documented as Tier 2 — not merged.

## 2. Paper vs live performance split
- **Date**: 2026-09-01
- **Author**: agent
- **Files**: `apps/api/app/trading/performance/engine.py`, `apps/api/app/api/trading.py`, `apps/api/app/api/v1.py`, `apps/web/app/performance/page.tsx`, `apps/web/app/portfolio/page.tsx`, `apps/web/app/positions/page.tsx`, `apps/web/app/orders/page.tsx`, `apps/web/lib/ui/SourceBanner.tsx`
- **What**: No blended paper+live metrics. Dedicated `/performance/live` and `/performance/paper`. UI source banners. Capital-at-risk already live-only (unchanged math; isolation test strengthened).

## 2. Leverage catalog page
- **Date**: 2026-08-30
- **Author**: agent
- **Files**: `apps/web/app/leverage/page.tsx`, `apps/web/lib/ui/AppHeader.tsx`, `apps/api/app/api/trading.py`, `apps/api/app/trading/vol_expansion/leverage.py`
- **What**: Tape → Leverage directory: category + clickable symbol. `GET /api/v1/trading/leverage` lists STORE.contracts. Not a signal.

## 2. Backtest realism (assumptions v2)
- **Date**: 2026-08-30
- **Author**: agent
- **Files**: `apps/api/app/trading/backtest.py`, `backtest_sim.py`, `funding_ingest.py`, `contract_specs.py`, `docs/market/BACKTEST_REALISM_AUDIT.md`
- **What**: Audit + gap close: VIP-0 maker/taker, 8h funding ingest, next-bar fill, isolated liq, `assumptionsVersion=2`. Old stored results not overwritten. Result **values** change.

## 3. Vol-expansion full-ladder accel + leverage-tier relevance
- **Date**: 2026-08-30
- **Author**: agent
- **Files**: `apps/api/app/trading/vol_expansion/{metrics,score,engine,leverage}.py`, `apps/api/app/workers/ingest.py`, `apps/api/app/config.py`, `apps/web/lib/ui/MomentumFlowChart.tsx`, `apps/web/app/vol-expansion/[symbol]/page.tsx`
- **What**: Composite acceleration over the full TF ladder; Ourbit maxLeverage ingested into STORE.contracts (12h); volatility_acceleration values change (cap 15, shape additive). Admission gate untouched.

## 3. UI/UX design-system contract
- **Date**: 2026-08-26
- **Author**: @mahdi
- **Files**: `docs/product/design/`, `.cursor/skills/crypto-dashboard-ui/SKILL.md`, `apps/web/lib/format.ts`, `apps/web/app/globals.css`
- **What**: Permanent product UI contract (tokens, formatters, agents). Semantic `--color-*` aliases. FEATURE UX PLAN before new UI. Does not change trading math.

## 4. AI-OS v2 (repository as agent memory)
- **Date**: 2026-08-26
- **Author**: @mahdi
- **Files**: `.cursor/rules/00-ai-os.mdc`, `docs/architecture/ai-operating-system.md`, `docs/prompts/agents/`, `AGENTS.md`
- **What**: Kernel retrieval rule, agent contracts, conversation protocol, ADR 005. Graph project name set to `home-mahdi-w-futures`. Invariants stay in AGENTS.md — prompts point, they do not copy.

## 5. Vol Expansion OI History Caching
- **Date**: 2026-08-26
- **Author**: @mahdi
- **Files**: `apps/api/app/storage/persist.py:62-83`, `apps/api/app/storage/persist.py:73-106`
- **What**: Added `_vol_expansion_payload()` and `_apply_vol_expansion()` to trim and restore vol-expansion data through Redis cache. Limits to `redis_cache_max_vol_expansion_symbols` (default 120).

## 6. AI News Pipeline Integration
- **Date**: 2026-08-25
- **Author**: @mahdi
- **Files**: `apps/api/app/ai/runtime.py:388-392`, `apps/api/app/news/engine.py`
- **What**: Connected RSS news ingestion to AI runtime. News articles flow through classification, impact scoring, and event clustering. Stored in `STORE.ai_news_articles`, `STORE.ai_news_signals`, `STORE.ai_news_events`.

## 7. Online Data Policy Gate
- **Date**: 2026-08-23
- **Author**: @mahdi
- **Files**: `apps/api/app/online/gate.py`, `apps/api/app/online/policy.py`, `apps/api/app/online/scope.py`
- **What**: Implemented full online data policy system with modes (offline/cached/selective/full), per-feature overrides, symbol whitelist/blacklist, and rate limiting. Every HTTP call to Ourbit passes through `online_scope` → `authorize()` → `note_response()`.

## 8. Security Headers Middleware
- **Date**: 2026-08-22
- **Author**: @mahdi
- **Files**: `apps/api/app/main.py:113-120`
- **What**: Added HTTP middleware that sets `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store` on all responses.

## Last Updated

2026-09-03
