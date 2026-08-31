# Security Boundary

> What's allowed, what's denied, why. Hard rules that must not be violated.

## Core Principle

**Ourbit Intelligence is a READ-ONLY dashboard.** It never places orders, modifies positions, or executes trades on the exchange. The dashboard is an intelligence layer — not a trading terminal.

## Write Paths Denied

Defined in `apps/api/app/config.py:113-128`. Every request to Ourbit goes through `OurbitClient._deny_write()` at `apps/api/app/ourbit/rest.py:56-60`.

```python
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
```

**Why**: Prevents accidental or malicious order execution. The AI sidecar must never be able to influence real money.

**Enforcement**: `_deny_write()` raises `OurbitDeniedError` before the HTTP request is sent. This is tested in `apps/api/tests/test_deny_writes.py`.

## Authentication Rules

| Rule | Implementation |
|------|---------------|
| All `/api/v1/*` and `/v1/*` endpoints require auth | `Depends(require_user)` in `apps/api/app/security/deps.py` |
| WebSocket connections require cookie auth | Checked in `_fanout()` and `ws_book()` at `apps/api/app/main.py:237-243` |
| Login rate limited to 10/minute | `@limiter.limit("10/minute")` at `apps/api/app/main.py:144` |
| Session cookie is HTTP-only | `httponly=True` at `apps/api/app/main.py:151` |
| Session cookie is Secure in production | `secure=cookie_secure` — defaults to `app_env == "production"` |

## API Keys

| Key | Purpose | Stored in |
|-----|---------|-----------|
| `OURBIT_API_KEY` | Ourbit private endpoint access | `.env` — never logged |
| `OURBIT_API_SECRET` | Request signing | `.env` — never logged |
| `OPENROUTER_API_KEY` | AI inference | `.env` — never logged |
| `SESSION_SECRET` | JWT signing | `.env` — never logged |

**Rule**: API keys are never logged, never returned in API responses, never stored in PostgreSQL or Redis.

## Security Headers

Applied to all HTTP responses via middleware at `apps/api/app/main.py:113-120`:

```
X-Content-Type-Options: nosniff
X-Frame-Options: DENY
Referrer-Policy: no-referrer
Cache-Control: no-store
```

## CORS Policy

- **Methods allowed**: GET, POST, PATCH, OPTIONS (no DELETE, no PUT)
- **Headers allowed**: Authorization, Content-Type
- **Credentials**: allowed
- **Origins**: configurable via `CORS_ORIGINS` env var

## Online Data Policy

The online data gate (`apps/api/app/online/`) controls every outbound HTTP request:

- **offline**: No requests allowed
- **cached**: Serve from cache only, deny live requests
- **selective**: Only allowed features/sources/types
- **full**: All data requests allowed (subject to rate limits)

Every Ourbit HTTP call passes through: `online_scope()` → `authorize()` → HTTP request → `note_response()`.

## Denied Operations

| Operation | Status | Reason |
|-----------|--------|--------|
| Order placement | DENIED | Read-only dashboard |
| Order cancellation | DENIED | Read-only dashboard |
| Position modification | DENIED | Read-only dashboard |
| Stop order changes | DENIED | Read-only dashboard |
| Plan order placement | DENIED | Read-only dashboard |
| Margin changes | DENIED | Read-only dashboard |
| Leverage changes | DENIED | Read-only dashboard |
| Position mode changes | DENIED | Read-only dashboard |

## Allowed Read Operations

| Operation | Path | Notes |
|-----------|------|-------|
| Ticker data | `public_get(/api/v1/contract/ticker)` | Subject to online policy |
| Kline data | `public_get(/api/v1/contract/kline/...)` | Subject to online policy |
| Order book depth | `public_get(/api/v1/contract/depth/...)` | Subject to online policy |
| Funding rate | `public_get(/api/v1/contract/funding_rate/...)` | Subject to online policy |
| Account assets | `private_get(/api/v1/private/account/assets)` | Requires API key |
| Open positions | `private_get(/api/v1/private/position/open_positions)` | Requires API key |
| History positions | `private_get(/api/v1/private/position/list/history_positions)` | Requires API key |
| Open orders | `private_get(/api/v1/private/order/list/open_orders/...)` | Requires API key |
| History orders | `private_get(/api/v1/private/order/list/history_orders)` | Requires API key |
| Order deals | `private_get(/api/v1/private/order/list/order_deals)` | Requires API key |

## Last Updated

2026-08-26 | @mahdi
