#!/usr/bin/env bash
# Deploy api + web only for low-RAM VPS (see docker-compose.vps.yml).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if [[ ! -f .env ]]; then
  if [[ -f .env.vps.example ]]; then
    cp .env.vps.example .env
    echo "Created .env from .env.vps.example — edit CORS_ORIGINS and passwords first."
  else
    echo "Missing .env — copy .env.vps.example to .env" >&2
    exit 1
  fi
fi

echo "Building and starting api + web (VPS overlay)..."
docker compose -f docker-compose.yml -f docker-compose.vps.yml up -d --build api web

echo ""
echo "Dashboard: http://$(hostname -I 2>/dev/null | awk '{print $1}'):3000"
echo "Check memory: docker stats --no-stream"
echo "Logs: docker compose -f docker-compose.yml -f docker-compose.vps.yml logs -f api"
