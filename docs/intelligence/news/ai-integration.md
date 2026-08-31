# AI integration

`NewsAnalyzer` ABC. MVP: `RuleBasedNewsAnalyzer`. Stub: `LLMNewsAnalyzer` (raises until injected). `CompositeNewsAnalyzer` runs rules first; LLM only if impact ≥ floor (default 70).

Reuse existing OpenRouter runtime, budget, cache, circuit. Do not classify every RSS item with an LLM.

Cost controls later: dedupe, cache, batch, priority, min impact, model tier.
