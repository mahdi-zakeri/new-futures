# Impact scoring

0–100 from event weight, source trust, keyword severity, entity importance, market relevance. Weights live in `impact_score()` and `EVENT_WEIGHT`.

Example: major exchange hack ≫ minor partnership ≫ generic commentary.

Recency: exponential half-life per event type (hack ~6h, regulation/ETF ~24h, macro ~48h).
