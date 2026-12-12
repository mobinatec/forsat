#!/usr/bin/env bash
set -euo pipefail
DOMAIN="test.forsat.mobinatec.ir"
EDGE_CONTAINER="codesazan-edge-1"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
command -v docker >/dev/null
command -v getent >/dev/null
docker inspect "$EDGE_CONTAINER" >/dev/null
docker network inspect autoparts_proxy >/dev/null
if ! getent ahostsv4 "$DOMAIN" >/dev/null; then
  echo "DNS for $DOMAIN does not resolve on the Forsat server; create/verify its A record first." >&2
  exit 1
fi
bash scripts/qa-up.sh
EDGE_CONFIG="$(docker inspect --format='{{range .Mounts}}{{if eq .Destination "/etc/nginx/conf.d/default.conf"}}{{.Source}}{{end}}{{end}}' "$EDGE_CONTAINER")"
if [[ -z "$EDGE_CONFIG" || ! -f "$EDGE_CONFIG" ]]; then
  echo "Could not locate mounted edge Nginx config; refusing to alter production proxy." >&2
  exit 1
fi
if ! docker inspect --format='{{range $name, $value := .NetworkSettings.Networks}}{{$name}} {{end}}' "$EDGE_CONTAINER" | grep -qw autoparts_proxy; then
  echo "Existing edge proxy is not attached to autoparts_proxy; refusing to change networks." >&2
  exit 1
fi
if ! grep -q "server_name $DOMAIN;" "$EDGE_CONFIG"; then
  cp "$EDGE_CONFIG" "$EDGE_CONFIG.forsat-qa-backup"
  cat >> "$EDGE_CONFIG" <<'NGINX_HTTP'

# FORSAT-QA-MANAGED-BEGIN HTTP
server {
  listen 80;
  server_name test.forsat.mobinatec.ir;
  server_tokens off;
  location ^~ /.well-known/acme-challenge/ {
    proxy_pass http://forsat-qa-web;
    proxy_set_header Host $host;
  }
  location / { return 301 https://$host$request_uri; }
}
# FORSAT-QA-MANAGED-END HTTP
NGINX_HTTP
fi
docker exec "$EDGE_CONTAINER" nginx -t
docker exec "$EDGE_CONTAINER" nginx -s reload
docker run --rm --network autoparts_proxy \
  -v forsat_qa_certbot_webroot:/var/www/certbot \
  -v /etc/letsencrypt:/etc/letsencrypt \
  certbot/certbot:latest certonly --webroot -w /var/www/certbot \
  -d "$DOMAIN" --agree-tos --non-interactive \
  --register-unsafely-without-email --keep-until-expiring
if [[ ! -s "/etc/letsencrypt/live/$DOMAIN/fullchain.pem" || ! -s "/etc/letsencrypt/live/$DOMAIN/privkey.pem" ]]; then
  echo "Let's Encrypt did not create the expected QA certificate." >&2
  exit 1
fi
if ! grep -q "FORSAT-QA-MANAGED-BEGIN HTTPS" "$EDGE_CONFIG"; then
  cat >> "$EDGE_CONFIG" <<'NGINX_HTTPS'

# FORSAT-QA-MANAGED-BEGIN HTTPS
server {
  listen 443 ssl;
  server_name test.forsat.mobinatec.ir;
  server_tokens off;
  ssl_certificate /etc/letsencrypt/live/test.forsat.mobinatec.ir/fullchain.pem;
  ssl_certificate_key /etc/letsencrypt/live/test.forsat.mobinatec.ir/privkey.pem;
  ssl_protocols TLSv1.2 TLSv1.3;
  add_header Strict-Transport-Security "max-age=31536000" always;
  add_header X-Content-Type-Options "nosniff" always;
  add_header Referrer-Policy "strict-origin-when-cross-origin" always;
  location / {
    proxy_pass http://forsat-qa-web;
    proxy_http_version 1.1;
    proxy_set_header Connection "";
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto https;
    proxy_read_timeout 120s;
    proxy_send_timeout 120s;
  }
}
# FORSAT-QA-MANAGED-END HTTPS
NGINX_HTTPS
fi
docker exec "$EDGE_CONTAINER" nginx -t
docker exec "$EDGE_CONTAINER" nginx -s reload
for path in / /admin/ /health /api/v1/auth/mode /api/v1/categories; do
  curl --fail --silent --show-error --max-time 20 "https://$DOMAIN$path" >/dev/null
  echo "Verified https://$DOMAIN$path"
done
curl --fail --silent --show-error "https://$DOMAIN/api/v1/auth/mode" |
  python3 -c 'import json,sys; data=json.load(sys.stdin); assert data.get("dev_login_enabled") is True, data; print("QA passwordless test login: enabled")'
echo "Forsat QA deployment and public HTTPS checks completed."
