#!/usr/bin/env python3
"""Render Cursor MCP config for futures repo."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path


def servers() -> dict:
    env = os.environ
    return {
        "codebase-memory-mcp": {"command": env["MCP_CODEBASE_MEMORY_BIN"]},
        "mcp-server-docker": {"command": "uvx", "args": ["mcp-server-docker"]},
        "context7": {"url": env["MCP_CONTEXT7_URL"]},
        "postgres": {
            "command": "uv",
            "args": ["run", "postgres-mcp", "--access-mode=unrestricted"],
            "env": {"DATABASE_URI": env["MCP_POSTGRES_URI"]},
        },
        "easy-redis-mcp": {
            "command": "npx",
            "args": ["-y", "easy-redis-mcp"],
            "env": {
                "REDIS_HOST": env["MCP_REDIS_HOST"],
                "REDIS_PORT": env["MCP_REDIS_PORT"],
                "REDIS_DB": env["MCP_REDIS_DB"],
                "REDIS_PWD": env["MCP_REDIS_PWD"],
                "REDIS_MODE": env["MCP_REDIS_MODE"],
            },
        },
        "clickhouse": {
            "command": "uv",
            "args": ["run", "--with", "mcp-clickhouse", "mcp-clickhouse"],
            "env": {
                "CLICKHOUSE_HOST": env["MCP_CLICKHOUSE_HOST"],
                "CLICKHOUSE_PORT": env["MCP_CLICKHOUSE_PORT"],
                "CLICKHOUSE_USER": env["MCP_CLICKHOUSE_USER"],
                "CLICKHOUSE_PASSWORD": env["MCP_CLICKHOUSE_PASSWORD"],
                "CLICKHOUSE_SECURE": env["MCP_CLICKHOUSE_SECURE"],
                "CLICKHOUSE_DATABASE": env["MCP_CLICKHOUSE_DATABASE"],
            },
        },
    }


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: render_mcp_json.py OUT.json", file=sys.stderr)
        return 1
    out = Path(sys.argv[1])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"mcpServers": servers()}, indent=2) + "\n", encoding="utf-8")
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
