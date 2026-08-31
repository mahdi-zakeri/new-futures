CREATE TABLE IF NOT EXISTS intel_scores (
  symbol TEXT PRIMARY KEY,
  payload JSONB NOT NULL,
  opportunity DOUBLE PRECISION NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS intel_alerts (
  id BIGSERIAL PRIMARY KEY,
  symbol TEXT NOT NULL,
  alert_type TEXT NOT NULL,
  severity TEXT NOT NULL,
  message TEXT NOT NULL,
  ts TIMESTAMPTZ NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS audit_log (
  id BIGSERIAL PRIMARY KEY,
  actor TEXT NOT NULL,
  action TEXT NOT NULL,
  detail JSONB,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS scoring_config (
  id INT PRIMARY KEY DEFAULT 1,
  weights JSONB NOT NULL DEFAULT '{"volatility":0.20,"volume":0.20,"momentum":0.15,"trend":0.15,"orderflow":0.10,"liquidity":0.10,"funding":0.05,"anomaly":0.05}'::jsonb,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS watchlists (
  id BIGSERIAL PRIMARY KEY,
  name TEXT NOT NULL,
  owner TEXT NOT NULL DEFAULT 'default',
  symbols JSONB NOT NULL DEFAULT '[]'::jsonb,
  UNIQUE (owner, name)
);

CREATE TABLE IF NOT EXISTS strategies (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  version TEXT NOT NULL,
  kind TEXT NOT NULL,
  config JSONB NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS strategy_versions (
  id BIGSERIAL PRIMARY KEY,
  strategy_id TEXT NOT NULL,
  version TEXT NOT NULL,
  config JSONB NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS signals (
  id TEXT PRIMARY KEY,
  symbol TEXT NOT NULL,
  strategy_id TEXT NOT NULL,
  strategy_version TEXT,
  feature_version TEXT,
  risk_version TEXT,
  direction TEXT NOT NULL,
  status TEXT NOT NULL,
  payload JSONB NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS backtest_runs (
  id TEXT PRIMARY KEY,
  strategy_id TEXT NOT NULL,
  symbol TEXT NOT NULL,
  feature_version TEXT,
  risk_version TEXT,
  config JSONB NOT NULL,
  result JSONB NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS session_definitions (
  name TEXT PRIMARY KEY,
  timezone TEXT NOT NULL,
  start_local TIME NOT NULL,
  end_local TIME NOT NULL
);

INSERT INTO session_definitions (name, timezone, start_local, end_local) VALUES
  ('ASIA', 'Asia/Tokyo', '09:00', '18:00'),
  ('LONDON', 'Europe/London', '08:00', '16:30'),
  ('NEW_YORK', 'America/New_York', '09:30', '16:00')
ON CONFLICT (name) DO NOTHING;

CREATE TABLE IF NOT EXISTS signal_validation_events (
  id BIGSERIAL PRIMARY KEY,
  signal_id TEXT NOT NULL,
  ts TIMESTAMPTZ NOT NULL,
  result TEXT NOT NULL,
  rule_score DOUBLE PRECISION,
  payload JSONB NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS signal_state_transitions (
  id BIGSERIAL PRIMARY KEY,
  signal_id TEXT NOT NULL,
  event_id TEXT NOT NULL,
  from_state TEXT,
  to_state TEXT NOT NULL,
  reason TEXT,
  price DOUBLE PRECISION,
  ts TIMESTAMPTZ NOT NULL,
  payload JSONB NOT NULL,
  UNIQUE (event_id)
);

CREATE TABLE IF NOT EXISTS signal_targets (
  signal_id TEXT PRIMARY KEY,
  entry DOUBLE PRECISION,
  stop_loss DOUBLE PRECISION,
  take_profit_1 DOUBLE PRECISION,
  take_profit_2 DOUBLE PRECISION,
  take_profit_final DOUBLE PRECISION,
  payload JSONB NOT NULL
);

CREATE TABLE IF NOT EXISTS signal_outcomes (
  signal_id TEXT PRIMARY KEY,
  label TEXT NOT NULL,
  final_r DOUBLE PRECISION,
  max_favorable_r DOUBLE PRECISION,
  max_adverse_r DOUBLE PRECISION,
  giveback_r DOUBLE PRECISION,
  payload JSONB NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS paper_positions (
  id TEXT PRIMARY KEY,
  signal_id TEXT NOT NULL,
  symbol TEXT NOT NULL,
  direction TEXT NOT NULL,
  status TEXT NOT NULL,
  payload JSONB NOT NULL,
  opened_at TIMESTAMPTZ,
  closed_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS position_events (
  id BIGSERIAL PRIMARY KEY,
  position_id TEXT NOT NULL,
  event_id TEXT NOT NULL,
  type TEXT NOT NULL,
  payload JSONB NOT NULL,
  ts TIMESTAMPTZ NOT NULL,
  UNIQUE (event_id)
);

CREATE TABLE IF NOT EXISTS position_stop_history (
  id BIGSERIAL PRIMARY KEY,
  position_id TEXT NOT NULL,
  from_stop DOUBLE PRECISION,
  to_stop DOUBLE PRECISION,
  reason TEXT NOT NULL,
  ts TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS position_tp_history (
  id BIGSERIAL PRIMARY KEY,
  position_id TEXT NOT NULL,
  level TEXT NOT NULL,
  price DOUBLE PRECISION,
  ts TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS trade_executions (
  id BIGSERIAL PRIMARY KEY,
  position_id TEXT NOT NULL,
  signal_id TEXT,
  qty DOUBLE PRECISION NOT NULL,
  price DOUBLE PRECISION NOT NULL,
  reason TEXT NOT NULL,
  ts TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS market_event_snapshots (
  id BIGSERIAL PRIMARY KEY,
  symbol TEXT NOT NULL,
  ts TIMESTAMPTZ NOT NULL,
  kind TEXT NOT NULL,
  payload JSONB NOT NULL
);

-- AI intelligence layer (audit / cost). Hot path remains STORE + Redis.
CREATE TABLE IF NOT EXISTS ai_tasks (
  id TEXT PRIMARY KEY,
  priority INT NOT NULL,
  task TEXT NOT NULL,
  symbol TEXT,
  status TEXT NOT NULL,
  enqueued_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ai_requests (
  id BIGSERIAL PRIMARY KEY,
  task TEXT NOT NULL,
  model TEXT,
  latency_s DOUBLE PRECISION,
  tokens_in INT,
  tokens_out INT,
  cost_est DOUBLE PRECISION,
  cache_hit BOOLEAN,
  error TEXT,
  prompt_version TEXT,
  input_hash TEXT,
  ts TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ai_analyses (
  id TEXT PRIMARY KEY,
  symbol TEXT NOT NULL,
  task TEXT NOT NULL,
  as_of_ts TIMESTAMPTZ NOT NULL,
  schema_version TEXT NOT NULL,
  payload JSONB NOT NULL,
  expires_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS ai_news_articles (
  id TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  url TEXT NOT NULL,
  source TEXT,
  published_at TIMESTAMPTZ,
  retrieved_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  excerpt TEXT,
  hash TEXT,
  classification JSONB
);

CREATE TABLE IF NOT EXISTS ai_news_events (
  id TEXT PRIMARY KEY,
  event_type TEXT,
  assets TEXT[],
  direction TEXT,
  impact TEXT,
  confirmation TEXT,
  source_count INT,
  published_at TIMESTAMPTZ,
  payload JSONB NOT NULL
);

CREATE TABLE IF NOT EXISTS ai_news_signals (
  id TEXT PRIMARY KEY,
  event_id TEXT,
  symbol TEXT,
  direction TEXT,
  impact TEXT,
  impact_now TEXT,
  confirmation TEXT,
  published_at TIMESTAMPTZ,
  as_of_ts TIMESTAMPTZ,
  payload JSONB NOT NULL
);

CREATE TABLE IF NOT EXISTS ai_signal_traces (
  id TEXT PRIMARY KEY,
  signal_id TEXT NOT NULL,
  symbol TEXT,
  as_of_ts TIMESTAMPTZ NOT NULL,
  payload JSONB NOT NULL
);

CREATE TABLE IF NOT EXISTS ai_usage_daily (
  day DATE NOT NULL,
  model TEXT NOT NULL,
  task TEXT NOT NULL,
  requests INT NOT NULL DEFAULT 0,
  spend_usd DOUBLE PRECISION NOT NULL DEFAULT 0,
  PRIMARY KEY (day, model, task)
);

CREATE TABLE IF NOT EXISTS ai_feedback (
  id BIGSERIAL PRIMARY KEY,
  target_id TEXT NOT NULL,
  kind TEXT NOT NULL,
  note TEXT,
  ts TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

