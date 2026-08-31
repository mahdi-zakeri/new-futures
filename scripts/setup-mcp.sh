#!/usr/bin/env bash
# Install + configure Cursor MCP for futures repo:
# docker (compose DBs), context7, codebase-memory, redis, postgres, clickhouse
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${MCP_ENV_FILE:-$ROOT/infra/mcp.env}"
CURSOR_DIR="$ROOT/.cursor"
MCP_JSON="${MCP_JSON_OUT:-$CURSOR_DIR/mcp.json}"
MCP_JSON_FALLBACK="$ROOT/infra/cursor-mcp.json"
GLOBAL_MCP="${HOME}/.cursor/mcp.json"

DOCKER_ONLY=0
MCP_ONLY=0
MERGE_GLOBAL=0
SKIP_DOCKER=0

usage() {
  cat <<EOF
Usage: $(basename "$0") [options]

  --docker-only     Start postgres/redis/clickhouse only
  --mcp-only        Write MCP config only (no docker)
  --merge-global    Merge into ~/.cursor/mcp.json (default: project .cursor/mcp.json)
  --skip-docker     Skip docker compose (MCP config still written)
  -h, --help

Env: MCP_ENV_FILE or $ROOT/infra/mcp.env (copy from infra/mcp.env.example)
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --docker-only) DOCKER_ONLY=1; shift ;;
    --mcp-only) MCP_ONLY=1; shift ;;
    --merge-global) MERGE_GLOBAL=1; shift ;;
    --skip-docker) SKIP_DOCKER=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage; exit 1 ;;
  esac
done

need() {
  command -v "$1" >/dev/null 2>&1 || { echo "Missing: $1" >&2; exit 1; }
}

load_env() {
  if [[ -f "$ENV_FILE" ]]; then
    # shellcheck disable=SC1090
    set -a
    source "$ENV_FILE"
    set +a
  elif [[ ! -f "$ROOT/infra/mcp.env.example" ]]; then
    echo "No $ENV_FILE — using defaults" >&2
  else
    echo "Tip: cp $ROOT/infra/mcp.env.example $ENV_FILE" >&2
  fi
  MCP_DOCKER_SERVICES="${MCP_DOCKER_SERVICES:-postgres redis clickhouse}"
  MCP_POSTGRES_URI="${MCP_POSTGRES_URI:-postgresql://ourbit:ourbit@127.0.0.1:15432/ourbit}"
  MCP_REDIS_HOST="${MCP_REDIS_HOST:-127.0.0.1}"
  MCP_REDIS_PORT="${MCP_REDIS_PORT:-6379}"
  MCP_REDIS_DB="${MCP_REDIS_DB:-0}"
  MCP_REDIS_PWD="${MCP_REDIS_PWD:-}"
  MCP_REDIS_MODE="${MCP_REDIS_MODE:-readwrite}"
  MCP_CLICKHOUSE_HOST="${MCP_CLICKHOUSE_HOST:-127.0.0.1}"
  MCP_CLICKHOUSE_PORT="${MCP_CLICKHOUSE_PORT:-8123}"
  MCP_CLICKHOUSE_USER="${MCP_CLICKHOUSE_USER:-default}"
  MCP_CLICKHOUSE_PASSWORD="${MCP_CLICKHOUSE_PASSWORD:-}"
  MCP_CLICKHOUSE_DATABASE="${MCP_CLICKHOUSE_DATABASE:-ourbit}"
  MCP_CLICKHOUSE_SECURE="${MCP_CLICKHOUSE_SECURE:-false}"
  MCP_CODEBASE_MEMORY_BIN="${MCP_CODEBASE_MEMORY_BIN:-${HOME}/.local/bin/codebase-memory-mcp}"
  MCP_CONTEXT7_URL="${MCP_CONTEXT7_URL:-https://mcp.context7.com/mcp}"
  MCP_PROJECT_PATH="${MCP_PROJECT_PATH:-$ROOT}"
}

wait_port() {
  local host="$1" port="$2" label="$3" tries="${4:-60}"
  local i=1
  while [[ $i -le $tries ]]; do
    if (echo >/dev/tcp/"$host"/"$port") >/dev/null 2>&1; then
      echo "  ok $label ($host:$port)"
      return 0
    fi
    sleep 1
    i=$((i + 1))
  done
  echo "  timeout $label ($host:$port)" >&2
  return 1
}

ensure_tools() {
  need docker
  need uv
  need npx
  if [[ ! -x "$MCP_CODEBASE_MEMORY_BIN" ]]; then
    echo "WARN: codebase-memory-mcp not found at $MCP_CODEBASE_MEMORY_BIN" >&2
    echo "      Install your codebase-memory MCP binary, then re-run." >&2
  fi
  echo "Prefetch MCP packages (postgres-mcp, mcp-clickhouse, mcp-server-docker)…"
  uv tool install postgres-mcp >/dev/null 2>&1 || true
  uvx mcp-server-docker --help >/dev/null 2>&1 || uv tool install mcp-server-docker >/dev/null 2>&1 || true
  uv run --with mcp-clickhouse mcp-clickhouse --help >/dev/null 2>&1 || true
}

up_docker() {
  echo "Docker compose: $MCP_DOCKER_SERVICES"
  cd "$ROOT"
  if docker compose version >/dev/null 2>&1; then
    docker compose up -d $MCP_DOCKER_SERVICES
  else
    docker-compose up -d $MCP_DOCKER_SERVICES
  fi
  echo "Wait ports…"
  wait_port 127.0.0.1 15432 postgres
  wait_port 127.0.0.1 "${MCP_REDIS_PORT}" redis
  wait_port 127.0.0.1 "${MCP_CLICKHOUSE_PORT}" clickhouse
}

write_mcp_json() {
  local target="$MCP_JSON"
  mkdir -p "$CURSOR_DIR"
  if ! python3 "$ROOT/scripts/render_mcp_json.py" "$target" >/dev/null 2>&1; then
    target="$MCP_JSON_FALLBACK"
    python3 "$ROOT/scripts/render_mcp_json.py" "$target" >/dev/null
    echo "WARN: wrote $target — install: cp $target $CURSOR_DIR/mcp.json" >&2
  fi
  if cp -f "$target" "$CURSOR_DIR/mcp.json" 2>/dev/null; then
    target="$CURSOR_DIR/mcp.json"
  fi
  echo "$target"
}

merge_global() {
  [[ -f "$GLOBAL_MCP" ]] || { echo "{}" > "$GLOBAL_MCP"; }
  python3 - "$GLOBAL_MCP" "$MCP_JSON" <<'PY'
import json, sys
from pathlib import Path

global_path = Path(sys.argv[1])
project_path = Path(sys.argv[2])
g = json.loads(global_path.read_text()) if global_path.stat().st_size else {}
p = json.loads(project_path.read_text())
g.setdefault("mcpServers", {})
g["mcpServers"].update(p.get("mcpServers", {}))
global_path.write_text(json.dumps(g, indent=2) + "\n")
print(global_path)
PY
}

verify() {
  echo "Smoke checks…"
  if command -v psql >/dev/null 2>&1; then
    psql "$MCP_POSTGRES_URI" -c "SELECT 1" >/dev/null 2>&1 && echo "  postgres query ok" || echo "  postgres query skip (psql fail)"
  fi
  if command -v redis-cli >/dev/null 2>&1; then
    redis-cli -h "$MCP_REDIS_HOST" -p "$MCP_REDIS_PORT" ping >/dev/null 2>&1 && echo "  redis ping ok" || echo "  redis ping skip"
  fi
  curl -sf "http://${MCP_CLICKHOUSE_HOST}:${MCP_CLICKHOUSE_PORT}/ping" >/dev/null 2>&1 && echo "  clickhouse ping ok" || echo "  clickhouse ping skip"
}

main() {
  load_env
  export MCP_CODEBASE_MEMORY_BIN MCP_CONTEXT7_URL MCP_POSTGRES_URI
  export MCP_REDIS_HOST MCP_REDIS_PORT MCP_REDIS_DB MCP_REDIS_PWD MCP_REDIS_MODE
  export MCP_CLICKHOUSE_HOST MCP_CLICKHOUSE_PORT MCP_CLICKHOUSE_USER MCP_CLICKHOUSE_PASSWORD
  export MCP_CLICKHOUSE_DATABASE MCP_CLICKHOUSE_SECURE

  if [[ $DOCKER_ONLY -eq 1 ]]; then
    need docker
    up_docker
    verify
    exit 0
  fi

  if [[ $MCP_ONLY -eq 0 && $SKIP_DOCKER -eq 0 ]]; then
    ensure_tools
    up_docker
  else
    ensure_tools
  fi

  if [[ $DOCKER_ONLY -eq 0 ]]; then
    path="$(write_mcp_json)"
    echo "Wrote $path"
    if [[ $MERGE_GLOBAL -eq 1 ]]; then
      MCP_JSON="$path"
      g="$(merge_global)"
      echo "Merged into $g"
    fi
    verify
    echo ""
    echo "Next:"
    echo "  1. Cursor Settings -> MCP -> reload window"
    echo "  2. Context7: enable context7 plugin if HTTP server not visible"
    echo "  3. Codebase Memory: index $MCP_PROJECT_PATH via index_repository"
    echo "  4. Docker MCP uses host docker socket (compose stack)"
    echo ""
    echo "Ports: postgres 15432, redis ${MCP_REDIS_PORT}, clickhouse HTTP ${MCP_CLICKHOUSE_PORT}"
  fi
}

main "$@"
