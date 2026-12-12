#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
if [[ ! -f .env.qa ]]; then
  umask 077
  {
    printf 'QA_POSTGRES_PASSWORD=%s\n' "$(openssl rand -hex 32)"
    printf 'QA_JWT_SECRET_KEY=%s\n' "$(openssl rand -hex 48)"
    printf 'QA_OTP_PEPPER=%s\n' "$(openssl rand -hex 48)"
    printf 'QA_ADMIN_BOOTSTRAP_PASSWORD=%s\n' "$(openssl rand -base64 36 | tr -d '\n')"
  } > .env.qa
  chmod 600 .env.qa
fi
docker network inspect autoparts_proxy >/dev/null 2>&1 || docker network create autoparts_proxy >/dev/null
COMPOSE=(docker compose --env-file .env.qa -f docker-compose.qa.yml)

"${COMPOSE[@]}" up --build -d --wait
curl --fail --silent --show-error http://127.0.0.1:58100/health >/dev/null
curl --fail --silent --show-error http://127.0.0.1:58180/ >/dev/null
curl --fail --silent --show-error http://127.0.0.1:58180/admin/ >/dev/null
curl --fail --silent --show-error http://127.0.0.1:58180/api/v1/auth/mode >/dev/null

"${COMPOSE[@]}" exec -T api alembic upgrade head
"${COMPOSE[@]}" exec -T api python -m scripts.import_geo_units
"${COMPOSE[@]}" exec -T api python -m scripts.seed_catalog
"${COMPOSE[@]}" exec -T api python -m scripts.verify_catalog
"${COMPOSE[@]}" exec -T api python -m scripts.seed_demo

echo
echo "Forsat QA is ready."
echo "Website: http://127.0.0.1:58180"
echo "Admin panel: http://127.0.0.1:58180/admin/"
echo "API: http://127.0.0.1:58100"
echo "Health: http://127.0.0.1:58100/health"
echo "Auth mode: http://127.0.0.1:58100/api/v1/auth/mode"
echo "Demo providers/services are labelled «نمونه»; no demo customers or orders were created."
