# Capability matrix

Y = implemented on that path. P = partial. N = no. Production = live **exchange execution**.

| Feature | Live | Historical | Replay | Backtest | Paper | Production | Rule | Strategy | AI | API | UI |
|---------|------|------------|--------|----------|-------|------------|------|----------|----|-----|-----|
| Ticker / opportunity | Y | P CH | N | N | N | N | N | overlay | context | Y | Y |
| Klines | Y top-N | P REST | Y | Y | Y | N | Y | Y | compact | Y | Y |
| Depth / deals | P | N | N | N | P | N | spread | P | N | Y | P |
| Funding now | Y | P | P stub | P stub | Y | N | warn | warn | context | Y | Y |
| OI snapshot | Y | P | N | N | N | N | N | N | context | Y | Y |
| Liquidations | N | N | N | N | N | N | N | N | N | empty | empty |
| Activity (تحرک) | Y closed | P ring | Y snap | optional key | Y snap | N | optional | optional | context | Y | Y |
| Capital flow | Y closed | P ring | Y snap (no live tape/OI) | flow_enabled | Y snap | N | optional | optional | N | Y | /flow |
| Indicators | Y | via klines | Y | Y | Y | N | Y | Y | allowlist | Y | chart |
| MTF | Y | Y | Y | Y | Y | N | Y | continuation | P | snap | P |
| Sessions | Y | Y | Y | Y | Y | N | Y | Y | N | Y | Y |
| Regime | Y | buckets | Y | Y | Y | N | Y | Y | context | Y | tags |
| Catalog strategies | Y | Y | Y | Y | Y | N | Y | Y | N | Y | Y |
| Custom AND rules | Y | Y | Y | Y | Y | N | Y | Y | N | Y | Y |
| Nested OR/NOT | N | N | N | N | N | N | N | N | N | N | N |
| Signal lifecycle | Y | N | Y | N | Y | N | consume | consume | stamp | Y | Y |
| Risk validate | Y | N | Y | Y | Y | N | N | size | cannot skip | Y | P |
| Paper fills | Y | N | Y | N | Y | N | N | N | optional block | Y | Y |
| Exchange orders | N | N | N | N | N | N | N | N | forbidden | denied | N |
| Replay | N | Y | Y | N | Y | N | Y | Y | N | Y | Y |
| Backtest | N | Y | N | Y | N | N | Y | Y | N | Y | Y |
| Walk-forward | N | Y | N | Y | N | N | Y | Y | N | Y | P |
| Ablation | N | Y | N | Y | N | N | Y | Y | N | Y | P |
| Bayesian opt | N | N | N | N | N | N | N | N | N | N | N |
| Monte Carlo | N | N | N | N | N | N | N | N | N | N | N |
| Prediction | N | N | N | N | N | N | N | N | N | N | N |
| News | Y | as-of | Y | Y flag | context | N | optional | optional | later | Y | Y |
| AI analysis | Y | N | N | N | stamp | N | N | N | Y | Y | Y |
| Alerts | Y | N | N | N | N | N | N | N | N | Y | Y+WS |
| Watchlists | Y | N | N | N | N | N | N | N | N | Y | Y |
| Experiments | N | N | N | N | N | N | N | N | N | N | N |
| Dataset versions | N | N | N | N | N | N | N | N | N | N | N |

## Shared systems (do not fork)

- `compute_features`, `evaluate_all`, `geometry` / `validate`
- `slice_completed` for historical clocks
- Activity optional keys only

## Do not share / do not merge

- Opportunity vs activity scores
- Activity vs capital flow (intensity vs participation/positioning)
- Backtest fills vs lifecycle/paper
- LLM vs rule evaluation
- Exchange account pages vs paper book
