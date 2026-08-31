"""On-demand symbol drill-down funnel: eligibility -> activity -> coherence -> routing -> gates.

Orchestration only — every stage composes an existing function from app.trading.activity,
app.trading.strategies, app.trading.pipeline, and app.trading.replay. Never called from the
ingest cycle; always request-triggered (see apps/api/app/api/trading.py's /funnel route).
"""

from app.trading.funnel.engine import run_funnel

__all__ = ["run_funnel"]
