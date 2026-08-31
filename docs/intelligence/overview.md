# Intelligence overview

**Status:** IMPLEMENTED sidecar. Empty `OPENROUTER_API_KEY` → UNAVAILABLE; trading continues.

**Package:** `app/ai/` (LangChain + OpenRouter). Trading path must not import LangChain except via `runtime` enqueue.

| Capability | Status |
|------------|--------|
| News ingest (RSS / Atom, no LLM required) | IMPLEMENTED |
| Capital flow (rules, Ourbit only) | IMPLEMENTED |
| Classification, impact, clustering | IMPLEMENTED (rules; LLM analyzer stub) |
| Coin / chart / signal explain / research QA | IMPLEMENTED |
| Policy stamps | IMPLEMENTED |
| Budget / RPM | IMPLEMENTED |
| Execute trades | FORBIDDEN |
| Set signal status | FORBIDDEN (deterministic policy) |
| Scan full universe | FORBIDDEN (top-K `ai_top_k`) |

Older [future/ai-extension.md](../future/ai-extension.md) is **partially superseded**.
