from __future__ import annotations

import logging
import time

from prometheus_client import Counter, Gauge, Histogram, generate_latest, CONTENT_TYPE_LATEST

log = logging.getLogger("ourbit.metrics")

ourbit_api_requests_total = Counter("ourbit_api_requests_total", "Ourbit REST calls", ["feature", "status"])
ourbit_api_request_latency = Histogram("ourbit_api_request_latency", "Ourbit REST latency seconds", ["feature"])
ourbit_api_errors_total = Counter("ourbit_api_errors_total", "Ourbit REST transport-level errors (no HTTP response)", ["feature", "kind"])
ourbit_bytes_total = Counter("ourbit_bytes_total", "Ourbit REST response bytes", ["feature", "source"])
ourbit_ws_connections = Gauge("ourbit_ws_connections", "Active Ourbit WS connections")
ourbit_ws_reconnects = Counter("ourbit_ws_reconnects_total", "Ourbit WS reconnects")
market_events_total = Counter("market_events_total", "Normalized market events", ["kind"])
market_event_latency = Histogram("market_event_latency", "Ingest cycle seconds")
feature_calculation_latency = Histogram("feature_calculation_latency", "Feature/score latency seconds")
scanner_calculation_latency = Histogram("scanner_calculation_latency", "Ranking latency seconds")
alerts_total = Counter("alerts_total", "Alerts emitted", ["type"])
signals_generated = Counter("signals_generated_total", "Rule signals", ["strategy"])
signals_invalidated = Counter("signals_invalidated_total", "Invalidated signals")
signals_triggered = Counter("signals_triggered_total", "Paper fills")
signals_expired = Counter("signals_expired_total", "Expired signals")
signals_ambiguous_exit = Counter("signals_ambiguous_exit_total", "Same-event TP and SL")
validation_snapshots = Counter("signal_validation_snapshots_total", "Validation snapshots")
signal_generation_latency = Histogram("signal_generation_latency_seconds", "Strategy eval seconds")
backtests_running = Gauge("backtests_running", "In-flight backtests")
backtest_duration = Histogram("backtest_duration_seconds", "Backtest wall seconds")
paper_positions = Gauge("paper_positions", "Open paper positions")
paper_pnl = Gauge("paper_unrealized_pnl", "Paper MTM")
session_open = Gauge("session_open", "Cash session currently open", ["session"])
session_overlap_active = Gauge("session_overlap_active", "Overlap currently active", ["overlap"])
session_signals = Gauge("session_signals", "Signals tagged with session", ["session"])


LAST_EVENT_TS = 0.0
LAST_SYNC_TS = 0.0
PROCESS_STARTED_AT = time.time()
DATA_FRESHNESS_S = Gauge("market_data_freshness_seconds", "Seconds since last ticker ingest")
ai_requests_total = Counter("ai_requests_total", "AI provider calls", ["task", "model", "result"])
ai_request_latency = Histogram("ai_request_latency_seconds", "AI provider latency", ["task"])
ai_tokens_total = Counter("ai_tokens_total", "AI tokens", ["task", "direction"])
ai_cost_usd = Counter("ai_cost_usd_total", "Estimated AI USD", ["task", "model"])
ai_cache_hits = Counter("ai_cache_hits_total", "AI cache hits", ["task"])
ai_failures_total = Counter("ai_failures_total", "AI failures", ["task", "kind"])
ai_circuit_open = Gauge("ai_circuit_open", "1 if AI circuit is open")
ai_queue_depth = Gauge("ai_queue_depth", "In-process AI queue depth")
news_sources_total = Gauge("news_sources_total", "Configured RSS sources")
news_sources_healthy = Gauge("news_sources_healthy", "RSS sources without last_error")
news_fetch_success = Counter("rss_fetch_success_total", "RSS fetch ok")
news_fetch_failure = Counter("rss_fetch_failure_total", "RSS fetch fail")
news_articles_ingested = Gauge("articles_ingested", "News articles ingested")
news_signals_generated = Gauge("news_signals_generated", "News signals in STORE")
flow_calculation_latency = Histogram("flow_calculation_latency_seconds", "Capital-flow refresh seconds")
flow_symbols_processed = Gauge("flow_symbols_processed", "Symbols scored in last flow refresh")
flow_events_total = Counter("flow_events_total", "Capital-flow events", ["kind"])
flow_data_quality_sparse = Gauge("flow_data_quality_sparse", "Flow rows with SPARSE coverage")
online_requests_allowed = Counter("online_requests_allowed_total", "Authorized online fetches", ["feature", "source", "data_type"])
online_requests_denied = Counter("online_requests_denied_total", "Blocked online fetches", ["feature", "code"])
online_bytes_total = Counter("online_bytes_total", "Response bytes counted under online policy", ["feature"])


def mark_event() -> None:
    global LAST_EVENT_TS
    LAST_EVENT_TS = time.time()
    DATA_FRESHNESS_S.set(0)


def mark_sync() -> None:
    global LAST_SYNC_TS
    LAST_SYNC_TS = time.time()


def snapshot() -> dict:
    now = time.time()
    return {
        "lastMarketEvent": LAST_EVENT_TS or None,
        "lastSuccessfulSync": LAST_SYNC_TS or None,
        "dataFreshnessSeconds": (now - LAST_EVENT_TS) if LAST_EVENT_TS else None,
    }


def render_metrics() -> tuple[bytes, str]:
    return generate_latest(), CONTENT_TYPE_LATEST
