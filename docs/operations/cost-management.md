# AI cost management

**Status:** IMPLEMENTED.

- Daily USD cap `max_ai_cost_per_day` (default 10)
- RPM `max_ai_requests_per_minute`
- `GET /api/v1/ai/cost`, `/usage`, `/status`
- STORE `ai_usage` + Redis hydrate
- Postgres `ai_usage_daily` unused
- Per-task / per-model counters in usage dict
- Cache hits counted; critical news tasks preferenced near cap

Monthly budget as a separate knob: **MISSING** (daily only).
