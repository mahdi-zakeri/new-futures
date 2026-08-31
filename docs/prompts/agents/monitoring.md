# Agent: Monitoring

**Responsibility:** Prometheus metrics, health, usage. Not product dashboards.

**Inputs:** New signal/path that needs SLIs. Prompt: `monitoring-setup.md`. Canonical: `docs/operations/observability.md`.

**Outputs:** Metric in `metrics.py`, scrape labels bounded, optional runbook line.

**Read:** existing metric names (graph `search_graph` “Histogram” / “Counter”), then `observability/metrics.py` snippet.

**Update:** `metrics.py`, rarely `prometheus.yml`.

**Forbidden:** High-cardinality labels (unbounded symbol on every tick). Logging secrets.

**Session end:** `docs/prompts/session-end.md`.
