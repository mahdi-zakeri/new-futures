from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    log_level: str = "INFO"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    cors_origins: str = "http://localhost:3000"
    dashboard_auth_required: bool = True
    dashboard_username: str = "admin"
    dashboard_password: str = "change-me"
    session_secret: str = "dev-only-change-me-please-use-32bytes"
    session_ttl_seconds: int = 86400
    # None = secure cookie only when app_env=production. Set false for remote HTTP (no TLS).
    session_cookie_secure: bool | None = None

    ourbit_contract_rest_url: str = "https://futures.ourbit.com"
    ourbit_spot_rest_url: str = "https://api.ourbit.com"
    ourbit_contract_ws_url: str = "wss://futures.ourbit.com/edge"
    ourbit_contract_ws_enabled: bool = False
    ourbit_api_key: str = ""
    ourbit_api_secret: str = ""
    ourbit_recv_window_ms: int = 10000

    database_url: str = "postgresql+asyncpg://ourbit:ourbit@localhost:5432/ourbit"
    redis_url: str = "redis://localhost:6379/0"
    clickhouse_url: str = "http://localhost:8123"
    clickhouse_db: str = "ourbit"
    memory_store: bool = False
    run_ingest_in_api: bool = True
    clickhouse_enabled: bool = False

    ticker_poll_seconds: float = 2.0
    score_interval_seconds: float = 15.0
    kline_enrich_seconds: float = 60.0
    depth_top_n: int = 20
    kline_top_n: int = 50
    # Comma-separated contract intervals for worker kline enrich (fewer = less RAM/CPU).
    ingest_kline_intervals: str = "Min5,Min15,Min30,Min60,Hour4,Day1"
    ingest_kline_concurrency: int = 4
    ingest_micro_concurrency: int = 4
    ingest_micro_seconds: float = 10.0
    hydrate_interval_seconds: float = 2.0
    # Symbol Admission Gate — Tier 1 (kline+depth) admission beyond rank/unusualVol/restricted_universe.
    # Disabled by default: composing this criterion never narrows today's admitted set.
    symbol_admission_gate_enabled: bool = False
    # 24h quote-currency turnover (amount24h, e.g. USDT) to newly admit a symbol to Tier 1.
    symbol_admission_volume_entry_usd: float = 5_000_000.0
    # Must be strictly below the entry threshold — hysteresis band to avoid flapping at the boundary.
    symbol_admission_volume_exit_usd: float = 3_000_000.0
    # Seconds a symbol must sit below the exit threshold before it is demoted out of Tier 1.
    symbol_admission_dwell_seconds: float = 120.0
    # Vol-expansion leverage ingest — analysis-priority metadata, NOT the Symbol Admission Gate.
    # Background refresh only; scoring reads STORE.contracts. Safe defaults: no env required.
    vol_expansion_leverage_refresh_hours: float = 12.0
    # Tunable default pending calibration against observed maxLeverage distribution.
    # Format: TIER:minMaxLeverage,... checked high-to-low (>= threshold).
    vol_expansion_leverage_tier_table: str = "CORE:75,MAJOR:40,STANDARD:20,HIGH_RISK:10,SPECULATIVE:0"
    vol_expansion_min_relevant_range_pct: str = "CORE:0.30,MAJOR:0.50,STANDARD:0.75,HIGH_RISK:1.00,SPECULATIVE:1.50"
    # Timeframe-decay weights for full-ladder acceleration composite (shorter TF → higher weight).
    vol_expansion_tf_decay_weights: str = "1h:1.00,6h:0.85,12h:0.70,24h:0.55,3D:0.40,7D:0.25,30D:0.15"
    # Log a warning when the leverage gate cuts volatility_acceleration by at least this many points.
    vol_expansion_leverage_suppress_warn_points: float = 3.0
    # Real-account capital-at-risk: a closed trade above this % of equity is flagged. Read live
    # from here everywhere — never a second hardcoded copy (see trading/performance/capital_risk.py).
    live_capital_at_risk_safe_threshold_pct: float = 2.0
    # Funding-rate history for perpetual backtests (STORE.funding_history, not a new DB).
    funding_history_refresh_seconds: float = 3600.0
    funding_history_max_pages: int = 8
    # Feature-level Ourbit traffic attribution (request/byte counters + /system/traffic).
    # Pure counter increments on the existing request path, no I/O, no lock contention — on by default.
    traffic_metrics_enabled: bool = True
    redis_cache_max_signals: int = 200
    redis_cache_max_activity_symbols: int = 80
    redis_cache_max_vol_expansion_symbols: int = 120
    news_enabled: bool = True
    api_rate_limit_per_minute: int = 120
    market_data_stale_seconds: float = 30.0
    signal_eval_top_n: int = 40

    # Trader performance & risk analytics (paper + live history)
    trader_min_sample_size: int = 10
    trader_max_consecutive_losses: int = 6
    trader_alert_cooldown_seconds: float = 300.0

    # AI intelligence layer (LangChain + OpenRouter). Empty key → UNAVAILABLE; trading continues.
    ai_enabled: bool = False
    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    # OpenRouter-only. Do not set global HTTP_PROXY (that would also send Ourbit/Redis through the VPN).
    # Docker: http://host.docker.internal:18071  (compose proxy-lan → host 127.0.0.1:20171)
    # Host:   http://127.0.0.1:20171
    openrouter_proxy: str = ""
    ai_model_fast: str = "openai/gpt-4o-mini"
    ai_model_standard: str = "openai/gpt-4o-mini"
    ai_model_strong: str = "openai/gpt-4o"
    ai_model_vision: str = ""
    max_ai_cost_per_day: float = 10.0
    max_ai_requests_per_minute: int = 20
    ai_conflict_blocks_new_entries: bool = False
    ai_top_k: int = 20
    news_rss_urls: str = ""
    news_api_key: str = ""
    news_poll_seconds: float = 300.0

    # Market activity (تحرک) — per-timeframe, rule-based. Does not replace opportunity.
    activity_accel_delta: float = 25.0
    activity_breakout_percentile: float = 97.0
    activity_min_weight_mass: float = 0.50
    activity_min_24h_notional: float = 0.0
    activity_max_spread_bps: float = 50.0
    activity_history_bars: int = 200

    # Key moving-average support/resistance test (compute_features::key_ma_test).
    # ATR-normalized distance, same approach as strategies.pullback_ema's pb_dist_atr —
    # not a strategy/funnel gate, a filterable/sortable feature dimension only (no
    # validated predictive evidence yet for "MA test" as a decision signal).
    # EMA9/EMA21/SMA20 are deliberately excluded from the default — too fast-moving to
    # act as a meaningful S/R level (price crosses them routinely, not "tests" them).
    key_ma_periods: str = "EMA50,EMA60,EMA200,SMA60"
    key_ma_test_atr: float = 0.5
    key_ma_test_lookback_bars: int = 5

    # Pattern discovery CLI (scripts/pattern_discovery.py) launched as a subprocess
    # from POST /api/v1/trading/pattern-discovery. Empty = auto-detect repo scripts/
    # or /app/scripts. Jobs dir empty = data/pattern_discovery_jobs under repo root.
    pattern_discovery_script: str = ""
    pattern_discovery_jobs_dir: str = ""

    # Compression pre-breakout warning (vol_expansion.metrics::compression_signal). Direction-
    # agnostic early-warning annotation only — not a strategy gate, not part of classify_state's
    # EARLY_EXPANSION/.../NORMALIZATION machine. Always computed on the 1h timeframe regardless
    # of the row's own primary timeframe, so every row reports the same cross-market-consistent
    # compression read (same rationale as ATR always being 14-period regardless of context).
    compression_lookback_bars: int = 20
    compression_below_avg_factor: float = 0.75
    compression_trend_down_factor: float = 0.80

    # Per-candle shape annotation on the rolling activity view (activity/rolling.py). Reuses
    # features.py::wick_pcts() verbatim for body/upper/lower — this only adds thresholds on top
    # of it. Descriptive/filterable dimension only, same framing as key_ma_test above — not a
    # strategy/funnel gate, no validated predictive evidence. Shape (HAMMER_SHAPE/
    # INVERTED_HAMMER_SHAPE) is geometry only: a hammer and a hanging man are the same shape and
    # differ only by preceding trend, so trend context is reported separately (see
    # candle_shape_trend_* below) rather than baked into the shape label itself.
    candle_shape_doji_body_pct: float = 0.05
    candle_shape_hammer_max_body_pct: float = 0.30
    candle_shape_hammer_min_shadow_to_body: float = 2.0
    candle_shape_hammer_max_opposite_shadow_pct: float = 0.10
    # Local trend-context measure for the combined hammer/hanging-man (or inverted-hammer/
    # shooting-star) label — NOT regime.py::ema_trend() (that needs a full features `values`
    # dict with EMA9/21/50+slope; computing it per candle across a 100-candle window x 13
    # timeframes on every request would be O(window) EMA recomputation per point, too expensive
    # for this Tier B on-demand path). Definition: compare the close immediately preceding the
    # candle to the close `candle_shape_trend_lookback_bars` further back; TREND_UP/DOWN if the
    # % change exceeds `candle_shape_trend_min_change_pct`, else RANGE. UNKNOWN when fewer than
    # `candle_shape_trend_lookback_bars` preceding candles exist in the window.
    candle_shape_trend_lookback_bars: int = 5
    candle_shape_trend_min_change_pct: float = 0.001

    # Candle drill-down explorer (standalone page, on-demand single-symbol — never precomputed,
    # never called from the ingest cycle). Ordered parent-to-child chain of raw Ourbit interval
    # names (sent directly as the `interval` query param to the existing GET
    # /markets/{symbol}/candles — that route's own interval_map.get(interval, interval) fallback
    # already passes a raw name like "Week1" straight through to kline_allowlist when it isn't a
    # short-name key, so no dashboard_kline_map entry was needed for this). Each parent's actual
    # child count is computed live from real fetched timestamps (child.t in
    # [parent.t, parent.t + parent_duration_seconds)) — never assumed from a hardcoded ratio.
    # Week1(7d)/Day1(1d)/Hour4/Min60/Min15/Min5/Min1 all divide their parent evenly in seconds;
    # Min30/Hour8 are deliberately skipped (they don't divide Hour4/Day1 evenly under this chain).
    # Config-driven so the chain can change (e.g. inserting a level) without a frontend rebuild.
    candle_drill_chain: str = "Week1,Day1,Hour4,Min60,Min15,Min5,Min1"

    # Online data policy — master switch. Feature enabled ≠ online allowed.
    online_data_enabled: bool = True
    online_data_mode: str = "full"  # offline | cached | selective | full
    online_data_features: str = ""  # selective allow-list
    online_data_sources: str = "ourbit,rss,openrouter"
    online_data_types: str = ""  # empty = all declared types
    online_data_symbol_mode: str = "all"  # all | whitelist | blacklist
    online_data_symbols: str = ""
    online_data_timeframes: str = ""
    online_data_min_interval_seconds: float = 0.0
    online_data_hourly_requests: int = 0
    online_data_hourly_bytes: int = 0
    online_data_daily_requests: int = 0
    online_data_daily_bytes: int = 0

    contract_kline_intervals: str = Field(
        default="Min1,Min5,Min15,Min30,Min60,Hour4,Hour8,Day1,Week1,Month1"
    )
    dashboard_kline_map: str = Field(
        default="1m:Min1,5m:Min5,15m:Min15,30m:Min30,1h:Min60,4h:Hour4,8h:Hour8,1d:Day1"
    )

    write_paths_denied: tuple[str, ...] = (
        "/api/v1/private/order/submit",
        "/api/v1/private/order/cancel",
        "/api/v1/private/order/cancel_with_external",
        "/api/v1/private/order/cancel_all",
        "/api/v1/private/planorder/place",
        "/api/v1/private/planorder/cancel",
        "/api/v1/private/planorder/cancel_all",
        "/api/v1/private/stoporder/cancel",
        "/api/v1/private/stoporder/cancel_all",
        "/api/v1/private/stoporder/change_price",
        "/api/v1/private/stoporder/change_plan_price",
        "/api/v1/private/position/change_margin",
        "/api/v1/private/position/change_leverage",
        "/api/v1/private/position/change_position_mode",
    )

    @property
    def ingest_kline_interval_list(self) -> list[str]:
        return [x.strip() for x in self.ingest_kline_intervals.split(",") if x.strip()]

    @property
    def key_ma_period_list(self) -> list[str]:
        return [x.strip().upper() for x in self.key_ma_periods.split(",") if x.strip()]

    @property
    def cors_origin_list(self) -> list[str]:
        return [x.strip() for x in self.cors_origins.split(",") if x.strip()]

    @property
    def kline_allowlist(self) -> set[str]:
        return {x.strip() for x in self.contract_kline_intervals.split(",") if x.strip()}

    @property
    def interval_map(self) -> dict[str, str]:
        out: dict[str, str] = {}
        for pair in self.dashboard_kline_map.split(","):
            if ":" in pair:
                a, b = pair.split(":", 1)
                out[a.strip()] = b.strip()
        return out

    @property
    def news_rss_list(self) -> list[str]:
        return [x.strip() for x in self.news_rss_urls.split(",") if x.strip()]

    @property
    def candle_drill_chain_list(self) -> list[str]:
        return [x.strip() for x in self.candle_drill_chain.split(",") if x.strip()]

    @property
    def ai_ready(self) -> bool:
        return bool(self.ai_enabled and self.openrouter_api_key)


@lru_cache
def get_settings() -> Settings:
    return Settings()
