# ADR 001: FastAPI Over Django

> Why we chose FastAPI instead of Django for the Ourbit Intelligence backend.

## Status

**Accepted** — 2026-08-01

## Context

Ourbit Intelligence needs:
1. High-concurrency HTTP server for real-time market data
2. WebSocket support for live dashboard updates
3. Async I/O for Ourbit API calls, Redis, PostgreSQL, ClickHouse
4. Lightweight deployment (single container, no ORM overhead)
5. OpenAPI/Swagger auto-generation for API documentation
6. Pydantic model validation for request/response schemas

## Decision

Use **FastAPI** as the backend framework.

## Options Considered

### FastAPI
- Native async/await with uvicorn
- Pydantic integration (Settings, request/response validation)
- WebSocket support built-in
- OpenAPI auto-generation
- No ORM — direct async SQL via asyncpg and raw Redis
- Lightweight: minimal boilerplate
- Mature ecosystem for Python 3.12+

### Django + Django REST Framework
- Mature ORM (Django ORM)
- Admin panel out of the box
- Large ecosystem and community
- Async support added in Django 4.1+ but still limited
- WebSocket support via Django Channels (adds complexity)
- Heavier deployment footprint
- REST framework adds abstraction layer

### Flask
- Simpler than Django but less structured
- No native async support (Flask 2.0+ has some)
- No built-in WebSocket
- Would need Flask-SocketIO or similar
- No native Pydantic integration

## Tradeoffs

| Factor | FastAPI | Django |
|--------|---------|--------|
| Async I/O | Native, first-class | Partial (Channels needed for WS) |
| WebSocket | Built-in | Django Channels (separate process) |
| Validation | Pydantic (auto) | DRF serializers (manual) |
| ORM | None (by design) | Django ORM (heavy) |
| API docs | Auto OpenAPI | DRF browsable + drf-yasg |
| Deployment size | ~50MB container | ~200MB container |
| Learning curve | Low (if you know Python typing) | Medium |
| Community size | Growing fast | Very large |

## Consequences

1. **No ORM** — We use raw asyncpg for PostgreSQL and orjson for serialization. This is intentional: the main data path is Redis (cache), not PostgreSQL. PG is for audit/persistence only.
2. **Pydantic everywhere** — Request validation, response models, settings, domain models all use Pydantic. Single validation layer.
3. **No admin panel** — We build our own dashboard (Next.js frontend) instead of relying on Django admin.
4. **Simpler deployment** — Single uvicorn process, no Gunicorn worker management, no ASGI/WSGI confusion.
5. **WebSocket is first-class** — Live dashboard updates via `/v1/intel/ws`, `/ws/markets`, `/ws/alerts`, `/ws/orderbook/{symbol}` all work natively.

## References

- FastAPI docs: https://fastapi.tiangolo.com/
- Project main.py: `apps/api/app/main.py`
- Settings: `apps/api/app/config.py`
- Domain models: `apps/api/app/domain/models.py`

## Last Updated

2026-08-26 | @mahdi
