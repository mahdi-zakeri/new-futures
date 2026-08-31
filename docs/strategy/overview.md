# Strategy overview

**Status:** IMPLEMENTED catalog + custom AND builder. Version `STRATEGY_CATALOG_VERSION = catalog:v1.1`.

**Code:** `app/trading/strategies.py`. No LLM.

## Catalog

| ID | Kind | Direction |
|----|------|-----------|
| momentum_breakout_long | breakout | LONG |
| momentum_breakdown_short | breakout | SHORT |
| mtf_trend_continuation | trend_continuation | BOTH |
| mean_reversion | mean_reversion | BOTH |

Custom strategies: POST `/api/v1/trading/strategies` stored in `STORE.custom_strategies` (memory). Evaluate via `custom_builder`.

## Lifecycle (required product path)

```
Idea → rules/config → Replay → Backtest → Walk-forward/ablation
    → Paper → (Production execution: MISSING)
```

Statuses DRAFT/TESTING/VALIDATED/PRODUCTION/DEPRECATED: **MISSING** as a workflow. Catalog entries are always “on” when `evaluate_all` runs.

## Shared vs not shared

Same `evaluate_all` in live, replay, backtest. Backtest does not run lifecycle validation loop.

## Do not

- Auto-emit orders from a passing rule
- Fold activity into evaluate as implicit signal (optional keys only)
