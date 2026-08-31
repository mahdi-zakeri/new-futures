# Future AI extension (not implemented)

```
IntelligenceProvider
  analyze_market()
  predict()
  explain()

RuleBasedIntelligenceProvider   # current, only implementation
OpenRouterIntelligenceProvider  # future — do not add dependency, key, or HTTP call
MLProvider                      # future
```

The production runtime must boot and generate signals with **zero** OpenAI/OpenRouter/Anthropic/Gemini/sklearn/torch.

When a future phase adds OpenRouter, inject a provider behind the same interface. Do not put network calls inside `app/trading/strategies.py`.
