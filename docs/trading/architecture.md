# Trading architecture (rule-based phase)

```
Ourbit REST → ingest worker → STORE/Redis
                ↓
         existing score_universe (unchanged)
                ↓
     Feature / Regime / Session / Strategy / Risk
                ↓
     Signals → Validator → Lifecycle → Paper simulator (no exchange orders)
                ↓
     Backtest / Research (same engines) → Dashboard
```

**This phase does not use AI, ML, LLMs, OpenRouter, embeddings, or model servers.**

Intelligence abstraction: `IntelligenceProvider` with only `RuleBasedIntelligenceProvider` wired. `predict()` returns `None`. See `docs/future/ai-extension.md`.

Existing scanner scores in `app/analytics/engine.py` stay the market overlay. New code lives in `app/trading/`.

## Architecture review (this phase)

- Deterministic path only: Ourbit market data → local features → regime/session → rules → risk → backtest/paper.
- Same `compute_features`, `evaluate_all`, and `geometry` functions are used in live eval, paper, and backtests.
- Backtests copy strategy config per run (catalog is not mutated). Fills include fee and slippage. Equity after close equals initial capital plus sum of net PnL.
- Sessions use IANA zones (`Asia/Tokyo`, `Europe/London`, `America/New_York`) so DST is handled by `zoneinfo`.
- `IntelligenceProvider.predict()` is unused. No OpenRouter, sklearn, or torch dependency.
- Postgres tables exist for strategies/signals/backtests; the live overlay still uses in-memory store + Redis intel cache (same pattern as the existing scanner).
- Rebuild the `web` image to pick up new Next.js pages (`docker-compose up -d --no-deps --build web`). API/worker pick up Python via the bind mount.

