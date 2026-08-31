# Roadmap

Priorities are product recommendations, not committed sprints. Code status is separate ([capabilities](capabilities.md)).

## P0 — make documented behavior true in operations

| Item | Why |
|------|-----|
| Web image rebuild on every UI change | `/activity` 404’d when the image predated the page |
| Log activity refresh failures at WARNING | Swallowing at DEBUG hid outages |
| Treat `docs/scoring.md` as deprecated | Wrong weights |

## P1 — reproducibility and history

| Item | Why |
|------|-----|
| Persist klines (ClickHouse) | Replay/backtest today depend on live REST + in-memory series |
| Persist activity snapshots | `GET .../activity/history` is a STORE ring, lost on restart |
| Persist signals/backtests | Schema exists; runtime is memory |
| Dataset id on every backtest/replay | Reproducibility requirement §48 |

## P2 — complete futures microstructure

| Item | Why |
|------|-----|
| OI velocity (holdVol delta) | Component exists, usually UNAVAILABLE |
| Funding history in features | Stubs today |
| Liquidations | Keep NOT_SUPPORTED until Ourbit path confirmed |
| Session RVOL baseline after enough bars | Partial by design |

## P3 — strategy science

| Item | Why |
|------|-----|
| Immutable strategy_version rows | Catalog string is not a workflow |
| Activity-bucket performance analytics | Needed to test “does HIGH activity help?” |
| Monte Carlo / robustness beyond walk-forward `LOW_ROBUSTNESS` flag | Planned, not coded |
| Nested OR/NOT rule builder | Custom builder is AND-only |

## P4 — explicitly out unless product changes

- LLM-generated orders
- Predict() as an entry trigger
- Unifying opportunity and activity into one score
- Full-universe 1m klines (rate limits)

## Risks

| Risk | Mitigation in code today |
|------|--------------------------|
| Look-ahead | `slice_completed` on replay + activity; backtest uses prefix `head` |
| AI bypassing risk | Policy cannot set status; `write_paths_denied`; trading must not import LangChain |
| Overfitting | Walk-forward + ablation exist; no auto optimizer writing production configs |
| Split-brain STORE | Worker vs API; hydrate Redis. Stale API if cache_trading fails |
| Forming bar in live features | Live `evaluate_universe` can see unclosed last bar; replay cannot. Documented difference |

## Technical debt

- Two scoring layers (24h opportunity vs TF activity) — keep both; do not merge
- Two feature paths (`analytics.engine` vs `trading.features`) — activity maps the latter; opportunity uses the former
- Backtest fill model ≠ replay lifecycle
- Postgres as “documentation schema”
- Stale markdown under `docs/architecture.md` and `docs/scoring.md`
