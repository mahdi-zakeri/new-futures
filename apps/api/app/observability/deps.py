"""Ping Redis, Postgres, ClickHouse with short timeouts. Never raise to the dashboard."""

from __future__ import annotations

import time
from typing import Any
from urllib.parse import urlparse

from app.config import Settings


def _pg_dsn(url: str) -> str:
    return url.replace("postgresql+asyncpg://", "postgresql://", 1)


async def ping_redis(persist: Any) -> dict[str, Any]:
    started = time.perf_counter()
    client = getattr(persist, "redis", None)
    if client is None:
        return {"name": "redis", "status": "skipped", "reason": "memory_store or not configured"}
    try:
        ok = await client.ping()
        info = await client.info()
        ms = round((time.perf_counter() - started) * 1000, 1)
        db = info.get("db0") or {}
        keys = db.get("keys") if isinstance(db, dict) else None
        return {
            "name": "redis",
            "status": "ok" if ok else "down",
            "pingMs": ms,
            "version": info.get("redis_version"),
            "uptimeSeconds": int(info.get("uptime_in_seconds") or 0),
            "usedMemoryBytes": int(info.get("used_memory") or 0),
            "usedMemoryHuman": info.get("used_memory_human"),
            "connectedClients": int(info.get("connected_clients") or 0),
            "keys": keys,
            "role": info.get("role"),
        }
    except Exception as exc:
        return {
            "name": "redis",
            "status": "down",
            "pingMs": round((time.perf_counter() - started) * 1000, 1),
            "error": type(exc).__name__,
        }


async def ping_postgres(settings: Settings) -> dict[str, Any]:
    started = time.perf_counter()
    dsn = _pg_dsn(settings.database_url)
    host = urlparse(dsn).hostname
    try:
        import asyncpg

        conn = await asyncpg.connect(dsn, timeout=0.6, command_timeout=0.6)
        try:
            await conn.execute("SELECT 1")
            version = await conn.fetchval("SHOW server_version")
            size = await conn.fetchval("SELECT pg_database_size(current_database())")
            activity = await conn.fetchval("SELECT count(*) FROM pg_stat_activity")
            db = await conn.fetchval("SELECT current_database()")
        finally:
            await conn.close()
        return {
            "name": "postgres",
            "status": "ok",
            "pingMs": round((time.perf_counter() - started) * 1000, 1),
            "host": host,
            "database": db,
            "version": version,
            "sizeBytes": int(size or 0),
            "activity": int(activity or 0),
        }
    except Exception as exc:
        return {
            "name": "postgres",
            "status": "down",
            "pingMs": round((time.perf_counter() - started) * 1000, 1),
            "host": host,
            "error": f"{type(exc).__name__}: {exc}"[:180],
        }


def ping_clickhouse(persist: Any, settings: Settings) -> dict[str, Any]:
    started = time.perf_counter()
    if not settings.clickhouse_enabled:
        return {"name": "clickhouse", "status": "skipped", "reason": "clickhouse_enabled=false"}
    ch = getattr(persist, "ch", None)
    if ch is None:
        return {"name": "clickhouse", "status": "skipped", "reason": "memory_store or not configured"}
    try:
        ch.query("SELECT 1")
        parts = 0
        bytes_on = 0
        try:
            q = ch.query(
                "SELECT count(), ifNull(sum(bytes_on_disk), 0) FROM system.parts "
                "WHERE active AND database = {db:String}",
                parameters={"db": settings.clickhouse_db},
            )
            row = (q.result_rows or [[0, 0]])[0]
            parts = int(row[0] or 0)
            bytes_on = int(row[1] or 0)
        except Exception:
            pass
        return {
            "name": "clickhouse",
            "status": "ok",
            "pingMs": round((time.perf_counter() - started) * 1000, 1),
            "database": settings.clickhouse_db,
            "parts": parts,
            "bytesOnDisk": bytes_on,
        }
    except Exception as exc:
        return {
            "name": "clickhouse",
            "status": "down",
            "pingMs": round((time.perf_counter() - started) * 1000, 1),
            "error": f"{type(exc).__name__}: {exc}"[:180],
        }
