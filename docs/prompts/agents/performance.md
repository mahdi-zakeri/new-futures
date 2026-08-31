# Agent: Performance

**Responsibility:** Ingest cycle time, Redis payload size, API handler cost, chart/main-thread cost. Trader `/performance` product work is Backend+Frontend, not this agent, unless the question is “why is it slow.”

**Inputs:** Symptom (slow cycle, fat `intel:trading`, jank). Prompt: `performance-optimization.md`.

**Outputs:** Measurement (metric, log, or repro) then a small change. No speculative caches.

**Read:** `docs/operations/performance.md`, then `trace_path` on the hot function.

**Update:** code + a metric if you add a timer. Note in `recent-changes.md`.

**Constraints:** Do not skip hydrate/online_scope to “go faster.” Do not widen Redis TTL as a substitute for fixing sync.

**Session end:** `docs/prompts/session-end.md`.
