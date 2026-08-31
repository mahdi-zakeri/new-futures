# Live trading boundary

```
Analysis (data, features, opportunity, activity, news, AI prose)
    → Signal (rules)
    → Risk (deterministic)
    → Paper position
    → Execution  [NOT IN THIS APPLICATION]
```

AI may stamp CONFIRMED/CONFLICT. It cannot size, cannot call Ourbit private order APIs, cannot set lifecycle to TRIGGERED by itself.

A future execution service would be a new component with its own authz — not an OpenRouter tool.
