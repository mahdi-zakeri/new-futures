# Strategy lifecycle

```
Idea
 → Rule design (catalog or AND conditions)
 → Parameter configuration
 → Historical replay (closed bars)
 → Backtest
 → Walk-forward / sensitivity / ablation
 → Out-of-sample window (walk_forward oos)
 → Paper (live overlay)
 → Production execution  [MISSING]
```

Gates: risk.validate on every signal; replay/backtest must use the same `evaluate_all`. Do not promote a strategy because live paper was green for a day without walk-forward.
