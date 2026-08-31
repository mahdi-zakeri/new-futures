# Monitoring

- `/metrics` Prometheus
- `/health/live` `/health/ready`
- `/api/v1/system` freshness timestamps
- Grafana optional; scrape `api:8000` via `infra/prometheus.yml`

Named metrics: ourbit_api_requests_total, ourbit_api_request_latency, ourbit_api_errors_total, ourbit_ws_connections, ourbit_ws_reconnects, market_events_total, market_event_latency, feature_calculation_latency, scanner_calculation_latency, alerts_total, market_data_freshness_seconds.
