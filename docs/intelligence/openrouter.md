# OpenRouter

**Status:** IMPLEMENTED `app/ai/provider.py`.

Config: `OPENROUTER_API_KEY`, `OPENROUTER_BASE_URL`, `OPENROUTER_PROXY`.

`OPENROUTER_PROXY` is applied only to the OpenRouter HTTP client. Do not set process-wide `HTTP_PROXY`/`HTTPS_PROXY` or Ourbit ingest will also go through the VPN.

Typical local client (Hiddify / Nekobox):

| Port | Protocol |
|------|----------|
| 20170 | SOCKS5 |
| 20171 | HTTP CONNECT |
| 20172 | HTTP CONNECT (alt) |

Those listeners are often **127.0.0.1 only**. Docker API/worker therefore use compose `proxy-lan`, which binds `0.0.0.0:18071` on the host and forwards to `127.0.0.1:20171`. Set:

```
OPENROUTER_PROXY=http://host.docker.internal:18071
```

Direct calls to `openrouter.ai` from this region may return HTTP 403 (`Access denied by security policy`). If the VPN node is down, CONNECT succeeds then TLS resets after Client Hello — switch node in the client, then retry.

Cost table in `budget.py`. Failures increment `ai_usage.failures`; circuit/budget can skip non-critical tasks.

