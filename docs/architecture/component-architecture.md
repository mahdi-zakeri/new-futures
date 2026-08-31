# Component architecture

| Component | Path | LLM? |
|-----------|------|------|
| REST client | `app/ourbit/rest.py` | no |
| Ingest | `app/workers/ingest.py` | enqueue only |
| Opportunity scorer | `app/analytics/engine.py` | no |
| Alerts | `app/analytics/alerts.py` + activity events | no |
| Features | `app/trading/features.py` | no |
| Activity | `app/trading/activity/` | no |
| Strategies | `app/trading/strategies.py` | no |
| Risk | `app/trading/risk.py` | no |
| Lifecycle | `app/trading/lifecycle*.py` | no |
| Paper | `app/trading/paper.py` | optional AI gate |
| Replay / backtest | `replay.py` / `backtest.py` | no |
| AI runtime | `app/ai/` | yes |
| API | `app/api/*.py` | — |
| Web | `apps/web` | — |
