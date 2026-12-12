#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
COMPOSE=(docker compose -f docker-compose.qa.yml)

"${COMPOSE[@]}" up --build -d --wait
curl --fail --silent --show-error http://127.0.0.1:58100/health >/dev/null

"${COMPOSE[@]}" exec -T api alembic upgrade head
"${COMPOSE[@]}" exec -T api python -m scripts.import_geo_units
"${COMPOSE[@]}" exec -T api python -m scripts.seed_catalog
"${COMPOSE[@]}" exec -T api python -m scripts.verify_catalog
"${COMPOSE[@]}" exec -T api python -m scripts.seed_demo

echo
echo "Forsat QA is ready."
echo "API: http://127.0.0.1:58100"
echo "Health: http://127.0.0.1:58100/health"
echo "Auth mode: http://127.0.0.1:58100/api/v1/auth/mode"
echo "Demo providers/services are labelled «نمونه»; no demo customers or orders were created."
