#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

if [[ -f .env ]]; then
  echo "Ya existe .env en $(pwd). Borralo primero si quieres regenerar secretos."
  exit 1
fi

dominio=""
if [[ -f /srv/caddy/.env ]]; then
  dominio="$(grep -E '^DOMINIO=' /srv/caddy/.env | head -n1 | cut -d= -f2- | tr -d '\r' || true)"
elif [[ -f /opt/homelab/stacks/caddy/.env ]]; then
  dominio="$(grep -E '^DOMINIO=' /opt/homelab/stacks/caddy/.env | head -n1 | cut -d= -f2- | tr -d '\r' || true)"
fi

if [[ -z "$dominio" ]]; then
  read -r -p "Dominio base (sin https://, ej. ejemplo.com): " dominio
fi

jwt_secret="$(openssl rand -hex 32)"
s3_access="nuphos$(openssl rand -hex 8)"
s3_secret="$(openssl rand -hex 24)"

umask 077
cat > .env <<EOF
DOMINIO=${dominio}
NUPHOS_SRC_DIR=/opt/nuphos-src
BACKEND_PORT=3100
RUSTFS_PORT=9100
RUNTIME_TAG=0.1.107-opencode
NUPHOS_JWT_SECRET=${jwt_secret}
S3_ACCESS_KEY=${s3_access}
S3_SECRET_KEY=${s3_secret}
ATLAS_ADMIN_TEAM_ID=
NUPHOS_JOIN_TOKEN=
EOF

chmod 600 .env
echo "Archivo .env generado con permisos 600 para nuphos.${dominio}"
