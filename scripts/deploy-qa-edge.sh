#!/usr/bin/env bash
set -euo pipefail

DOMAIN="test.forsat.mobinatec.ir"
EDGE_CONTAINER="codesazan-edge-1"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

command -v docker >/dev/null
command -v getent >/dev/null
command -v openssl >/dev/null
docker inspect "$EDGE_CONTAINER" >/dev/null
docker network inspect autoparts_proxy >/dev/null

if ! getent ahostsv4 "$DOMAIN" >/dev/null; then
  echo "DNS for $DOMAIN does not resolve on the Forsat server." >&2
  exit 1
fi

# Keep database, token and OTP secrets stable; rotate only the QA admin password.
if [[ ! -s .env.qa ]]; then
  umask 077
  {
    printf 'QA_POSTGRES_PASSWORD=%s\n' "$(openssl rand -hex 32)"
    printf 'QA_JWT_SECRET_KEY=%s\n' "$(openssl rand -hex 48)"
    printf 'QA_OTP_PEPPER=%s\n' "$(openssl rand -hex 48)"
    printf 'QA_ADMIN_BOOTSTRAP_PASSWORD=%s\n' "$(openssl rand -hex 32)"
  } > .env.qa
fi
new_admin_password="$(openssl rand -hex 32)"
if grep -q '^QA_ADMIN_BOOTSTRAP_PASSWORD=' .env.qa; then
  sed -i "s/^QA_ADMIN_BOOTSTRAP_PASSWORD=.*/QA_ADMIN_BOOTSTRAP_PASSWORD=$new_admin_password/" .env.qa
else
  printf 'QA_ADMIN_BOOTSTRAP_PASSWORD=%s\n' "$new_admin_password" >> .env.qa
fi
chmod 600 .env.qa

# This script only starts the isolated forsat-qa Compose project.
bash scripts/qa-up.sh
COMPOSE=(docker compose --env-file .env.qa -p forsat-qa -f docker-compose.qa.yml)
"${COMPOSE[@]}" exec -T api python -m scripts.rotate_qa_admin

EDGE_CONFIG="$(docker inspect --format='{{range .Mounts}}{{if eq .Destination "/etc/nginx/conf.d/default.conf"}}{{.Source}}{{end}}{{end}}' "$EDGE_CONTAINER")"
if [[ -z "$EDGE_CONFIG" || ! -f "$EDGE_CONFIG" ]]; then
  echo "Could not locate the mounted edge Nginx config; refusing to alter the production proxy." >&2
  exit 1
fi
if ! docker inspect --format='{{range $name, $value := .NetworkSettings.Networks}}{{$name}} {{end}}' "$EDGE_CONTAINER" | grep -qw autoparts_proxy; then
  echo "Existing edge proxy is not attached to autoparts_proxy." >&2
  exit 1
fi

if ! grep -q 'FORSAT-QA-MANAGED-BEGIN HTTP' "$EDGE_CONFIG"; then
  cp "$EDGE_CONFIG" "$EDGE_CONFIG.before-forsat-qa"
  printf '%s\n' \
    '' \
    '# FORSAT-QA-MANAGED-BEGIN HTTP' \
    'server {' \
    '  listen 80;' \
    '  server_name test.forsat.mobinatec.ir;' \
    '  server_tokens off;' \
    '  location ^~ /.well-known/acme-challenge/ {' \
    '    proxy_pass http://forsat-qa-web;' \
    '    proxy_set_header Host $host;' \
    '  }' \
    '  location / { return 301 https://$host$request_uri; }' \
    '}' \
    '# FORSAT-QA-MANAGED-END HTTP' >> "$EDGE_CONFIG"
fi

docker exec "$EDGE_CONTAINER" nginx -t
docker exec "$EDGE_CONTAINER" nginx -s reload

# Prove the HTTP-01 challenge path reaches the QA-only webroot before contacting ACME.
docker run --rm --entrypoint sh -v forsat_qa_certbot_webroot:/var/www/certbot certbot/certbot:latest \
  -c 'mkdir -p /var/www/certbot/.well-known/acme-challenge && printf qa-probe > /var/www/certbot/.well-known/acme-challenge/qa-probe'
challenge_body="$(curl --noproxy '*' --resolve "$DOMAIN:80:127.0.0.1" --fail --silent --show-error --max-time 15 "http://$DOMAIN/.well-known/acme-challenge/qa-probe")"
if [[ "$challenge_body" != "qa-probe" ]]; then
  echo "HTTP-01 challenge path did not reach the QA webroot." >&2
  exit 1
fi

# Certbot may keep the certificate under a suffixed lineage (for example
# DOMAIN-0001). Discover by certificate SAN instead of assuming the lineage name.
find_qa_certificate() {
  local minimum_seconds="$1" discovered
  CERT_DIR=""
  # /etc/letsencrypt is a Docker named/bind-mounted volume on this host.
  # Certbot writes inside the container, so inspect the mounted volume from
  # the same image rather than looking for files on the runner/host filesystem.
  discovered="$(docker run --rm --volumes-from "$EDGE_CONTAINER" --entrypoint sh \
    certbot/certbot:latest -c '
      domain="$1"
      minimum_seconds="$2"
      for candidate in /etc/letsencrypt/live/*; do
        [ -s "$candidate/fullchain.pem" ] && [ -s "$candidate/privkey.pem" ] || continue
        if openssl x509 -in "$candidate/fullchain.pem" -noout -checkhost "$domain" >/dev/null 2>&1 \
          && openssl x509 -in "$candidate/fullchain.pem" -noout -checkend "$minimum_seconds" >/dev/null 2>&1; then
          printf "%s\n" "$candidate"
          exit 0
        fi
      done
      exit 1
    ' sh "$DOMAIN" "$minimum_seconds")" || return 1
  [[ -n "$discovered" ]] || return 1
  CERT_DIR="$discovered"
  return 0
}

# Certbot's normal renewal window is 30 days. Reuse any matching lineage while
# safely valid; this also handles Certbot-created -0001/-0002 lineage names.
if find_qa_certificate 604800; then
  echo "Reusing valid QA TLS certificate from $CERT_DIR."
else
  certbot_status=0
  # Use a dedicated lineage name. The default Certbot lineage on this host may
  # belong to another vhost or contain a different SAN set; in that case Certbot
  # reports "not yet due" for the unrelated lineage and no QA certificate exists.
  QA_CERT_NAME="forsat-qa-test-forsat-mobinatec-ir"
  docker run --rm --network autoparts_proxy \
    -v forsat_qa_certbot_webroot:/var/www/certbot \
    --volumes-from "$EDGE_CONTAINER" \
    certbot/certbot:latest certonly --webroot -w /var/www/certbot \
    --cert-name "$QA_CERT_NAME" -d "$DOMAIN" --agree-tos --non-interactive \
    --register-unsafely-without-email --keep-until-expiring --no-directory-hooks || certbot_status=$?
  if (( certbot_status != 0 )) && ! find_qa_certificate 86400; then
    echo "Certbot failed with exit code $certbot_status and no usable QA certificate exists." >&2
    exit "$certbot_status"
  fi
  find_qa_certificate 86400 || {
    echo "No certificate valid for $DOMAIN could be found after Certbot." >&2
    exit 1
  }
fi

# The certificate lineage is discovered inside the Certbot volume. Validate it
# from the edge proxy container too: the host may not expose Docker volume data
# at the same filesystem path even though both containers mount the same volume.
if ! docker exec "$EDGE_CONTAINER" test -s "$CERT_DIR/fullchain.pem"; then
  echo "QA edge proxy cannot read the discovered certificate: $CERT_DIR/fullchain.pem" >&2
  echo "The Certbot container must use the edge proxy's /etc/letsencrypt volume." >&2
  exit 1
fi
if ! docker exec "$EDGE_CONTAINER" test -s "$CERT_DIR/privkey.pem"; then
  echo "QA edge proxy cannot read the discovered private key: $CERT_DIR/privkey.pem" >&2
  echo "The Certbot container must use the edge proxy's /etc/letsencrypt volume." >&2
  exit 1
fi
if ! docker exec "$EDGE_CONTAINER" openssl x509 -in "$CERT_DIR/fullchain.pem" -noout -checkhost "$DOMAIN" >/dev/null 2>&1; then
  echo "The certificate visible to the edge proxy does not cover $DOMAIN: $CERT_DIR/fullchain.pem" >&2
  exit 1
fi
if ! docker exec "$EDGE_CONTAINER" openssl x509 -in "$CERT_DIR/fullchain.pem" -noout -checkend 86400 >/dev/null 2>&1; then
  echo "The certificate visible to the edge proxy expires too soon: $CERT_DIR/fullchain.pem" >&2
  exit 1
fi

if grep -q 'FORSAT-QA-MANAGED-BEGIN HTTPS' "$EDGE_CONFIG"; then
  EDGE_CONFIG_PATH="$EDGE_CONFIG" EDGE_CERT_DIR="$CERT_DIR" python3 - <<'PY'
import os
from pathlib import Path
import re

path = Path(os.environ["EDGE_CONFIG_PATH"])
cert_dir = os.environ["EDGE_CERT_DIR"]
text = path.read_text()
start = text.index("# FORSAT-QA-MANAGED-BEGIN HTTPS")
end_marker = "# FORSAT-QA-MANAGED-END HTTPS"
end = text.index(end_marker, start) + len(end_marker)
block = text[start:end]
block, cert_count = re.subn(r"(?m)^\s*ssl_certificate\s+[^;]+;", f"  ssl_certificate {cert_dir}/fullchain.pem;", block)
block, key_count = re.subn(r"(?m)^\s*ssl_certificate_key\s+[^;]+;", f"  ssl_certificate_key {cert_dir}/privkey.pem;", block)
if cert_count != 1 or key_count != 1:
    raise SystemExit("Expected exactly one QA certificate and key directive in managed HTTPS block")
path.write_text(text[:start] + block + text[end:])
PY
else
  printf '%s\n' \
    '' \
    '# FORSAT-QA-MANAGED-BEGIN HTTPS' \
    'server {' \
    '  listen 443 ssl;' \
    '  server_name test.forsat.mobinatec.ir;' \
    "  ssl_certificate $CERT_DIR/fullchain.pem;" \
    "  ssl_certificate_key $CERT_DIR/privkey.pem;" \
    '  ssl_protocols TLSv1.2 TLSv1.3;' \
    '  add_header Strict-Transport-Security "max-age=31536000" always;' \
    '  add_header X-Content-Type-Options "nosniff" always;' \
    '  add_header Referrer-Policy "strict-origin-when-cross-origin" always;' \
    '  location / {' \
    '    proxy_pass http://forsat-qa-web;' \
    '    proxy_http_version 1.1;' \
    '    proxy_set_header Connection "";' \
    '    proxy_set_header Host $host;' \
    '    proxy_set_header X-Real-IP $remote_addr;' \
    '    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;' \
    '    proxy_set_header X-Forwarded-Proto https;' \
    '    proxy_read_timeout 120s;' \
    '    proxy_send_timeout 120s;' \
    '  }' \
    '}' \
    '# FORSAT-QA-MANAGED-END HTTPS' >> "$EDGE_CONFIG"
fi

docker exec "$EDGE_CONTAINER" nginx -t
docker exec "$EDGE_CONTAINER" nginx -s reload

for path in / /admin/ /health /api/v1/auth/mode /api/v1/categories; do
  curl --noproxy '*' --fail --silent --show-error --max-time 20 "https://$DOMAIN$path" >/dev/null
  echo "Verified $path"
done

curl --noproxy '*' --fail --silent --show-error "https://$DOMAIN/api/v1/auth/mode" |
  python3 -c 'import json,sys; data=json.load(sys.stdin); assert data.get("dev_login_enabled") is True, data; print("QA test login enabled")'

dev_payload='{"phone":"+989120000001"}'
curl --noproxy '*' --fail --silent --show-error -H 'Content-Type: application/json' \
  -d "$dev_payload" "https://$DOMAIN/api/v1/auth/dev-login" |
  python3 -c 'import json,sys; data=json.load(sys.stdin); assert data.get("access_token"), data; print("QA customer dev-login verified")'

admin_password="$(sed -n 's/^QA_ADMIN_BOOTSTRAP_PASSWORD=//p' .env.qa | head -n1)"
admin_payload="$(ADMIN_PASSWORD="$admin_password" python3 -c 'import json,os; print(json.dumps({"email":"qa-admin@forsat.local","password":os.environ["ADMIN_PASSWORD"]}))')"
curl --noproxy '*' --fail --silent --show-error -H 'Content-Type: application/json' \
  -d "$admin_payload" "https://$DOMAIN/api/v1/admin-auth/login" |
  python3 -c 'import json,sys; data=json.load(sys.stdin); assert data.get("access_token"), data; print("QA admin login verified")'

echo "Forsat QA website, API, test authentication, admin login and TLS are ready."
