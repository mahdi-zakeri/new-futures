# ADR 004: Write Paths Denied

> Why all order endpoints are blocked in the dashboard adapter.

## Status

**Accepted** — 2026-08-15

## Context

Ourbit Intelligence uses the Ourbit exchange REST API to fetch market data and account information. The same API provides endpoints for placing orders, modifying positions, and managing stop-loss/take-profit levels.

The question: should the dashboard adapter be allowed to call write endpoints?

## Decision

**All write endpoints are denied.** The `OurbitClient` checks every request against `write_paths_denied` and raises `OurbitDeniedError` before the HTTP request is sent. This is a hard block, not configurable at runtime.

## Rationale

### 1. Separation of Concerns
The dashboard is an **intelligence layer** — it scores, ranks, and analyzes. It does not trade. Mixing read and write in the same adapter creates confusion about what the system does.

### 2. Safety
- A bug in scoring could accidentally trigger orders
- AI sidecar must never influence real money
- Frontend bugs could send unintended API calls
- Race conditions between dashboard updates and trading logic

### 3. Auditability
Read-only systems are simpler to audit. No need to track which process placed which order.

### 4. Cost Control
Write endpoints are more expensive (higher rate limits, more logging). Blocking them at the adapter level prevents accidental budget spikes.

## Blocked Endpoints

From `apps/api/app/config.py:113-128`:

```python
write_paths_denied = (
    # Order management
    "/api/v1/private/order/submit",
    "/api/v1/private/order/cancel",
    "/api/v1/private/order/cancel_with_external",
    "/api/v1/private/order/cancel_all",

    # Plan orders
    "/api/v1/private/planorder/place",
    "/api/v1/private/planorder/cancel",
    "/api/v1/private/planorder/cancel_all",

    # Stop orders
    "/api/v1/private/stoporder/cancel",
    "/api/v1/private/stoporder/cancel_all",
    "/api/v1/private/stoporder/change_price",
    "/api/v1/private/stoporder/change_plan_price",

    # Position management
    "/api/v1/private/position/change_margin",
    "/api/v1/private/position/change_leverage",
    "/api/v1/private/position/change_position_mode",
)
```

## Enforcement

```
Request → OurbitClient.public_get() or private_get()
                ↓
         _deny_write(path)
                ↓
         Check path against write_paths_denied
                ↓
         Match found? → raise OurbitDeniedError("REFUSED: ...")
         No match?   → Proceed with HTTP request
```

Implementation: `apps/api/app/ourbit/rest.py:56-60`

Test coverage: `apps/api/tests/test_deny_writes.py`

## Consequences

1. **No order placement possible** — Even with valid API credentials, the adapter refuses to place orders.
2. **AI cannot influence orders** — Since orders can't be placed, AI bias/recommendations are purely informational.
3. **Paper trading is separate** — Paper positions are tracked in-memory (`STORE.paper`) and in PostgreSQL, but never affect real exchange positions.
4. **Future extension**: If trading is ever needed, it should be a **separate adapter** (`OurbitTradingClient`) with its own security boundaries, not a modification of the dashboard adapter.

## What IS Allowed

| Operation | Endpoint | Why |
|-----------|----------|-----|
| Read ticker | `public_get(/api/v1/contract/ticker)` | Market data |
| Read klines | `public_get(/api/v1/contract/kline/...)` | Chart data |
| Read depth | `public_get(/api/v1/contract/depth/...)` | Order book |
| Read funding | `public_get(/api/v1/contract/funding_rate/...)` | Funding rate |
| Read assets | `private_get(/api/v1/private/account/assets)` | Account balance |
| Read positions | `private_get(/api/v1/private/position/open_positions)` | Current positions |
| Read history | `private_get(/api/v1/private/position/list/history_positions)` | Position history |
| Read orders | `private_get(/api/v1/private/order/list/open_orders/...)` | Open orders |
| Read order history | `private_get(/api/v1/private/order/list/history_orders)` | Order history |

## References

- Write deny check: `apps/api/app/ourbit/rest.py:56-60`
- Denied paths: `apps/api/app/config.py:113-128`
- Tests: `apps/api/tests/test_deny_writes.py`
- AGENTS.md rule: "No exchange writes. `write_paths_denied` blocks all Ourbit private order endpoints."

## Last Updated

2026-08-26 | @mahdi
