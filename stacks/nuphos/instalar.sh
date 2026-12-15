#!/usr/bin/env bash
set -euo pipefail

# Homelab: instalador de Nuphos self-hosted + OpenCode Go.
# Ejecutar como root (sudo bash /opt/homelab/stacks/nuphos/instalar.sh).

if [[ "$(id -u)" -ne 0 ]]; then
  echo "Ejecuta este script con sudo: sudo bash $0" >&2
  exit 1
fi

STACK_DIR="$(cd "$(dirname "$0")" && pwd)"
SRC_DIR="/opt/nuphos-src"
CADDY_DIR="/opt/homelab/stacks/caddy"

echo "== 1. Codigo fuente de Nuphos =="
if [[ -d "${SRC_DIR}/.git" ]]; then
  git -C "${SRC_DIR}" pull --ff-only || true
else
  git clone --depth 1 https://github.com/nuphos/nuphos.git "${SRC_DIR}"
fi

echo "== 2. Archivo .env =="
cd "${STACK_DIR}"
if [[ ! -f .env ]]; then
  bash ./init-env.sh
else
  echo ".env ya existe, se conserva."
fi

dominio="$(grep -E '^DOMINIO=' .env | head -n1 | cut -d= -f2- | tr -d '\r')"

echo "== 3. Levantando contenedores (mongo, redis, rustfs, backend, runtime) =="
docker compose up -d --build
docker compose ps

echo "== 4. Esperando a que nuphos-backend este healthy =="
for i in $(seq 1 60); do
  st="$(docker inspect -f '{{.State.Health.Status}}' nuphos-backend 2>/dev/null || echo starting)"
  if [[ "$st" == "healthy" ]]; then
    echo "nuphos-backend healthy"
    break
  fi
  sleep 2
done

echo "== 5. Actualizando Caddy =="
if [[ -f /opt/homelab/stacks/caddy/Caddyfile && -d /srv/caddy ]]; then
  install -m 640 -o root -g caddy /opt/homelab/stacks/caddy/Caddyfile /srv/caddy/Caddyfile
  docker restart caddy >/dev/null || true
fi

echo "== 6. Bootstrap inicial (usuario admin + equipo) =="
boot_out="$(docker compose exec -T backend nuphos-admin bootstrap --email "admin@${dominio}" --team Homelab)"
echo "${boot_out}"

team_id="$(printf '%s\n' "${boot_out}" | grep -oE 'ATLAS_ADMIN_TEAM_ID=[a-f0-9]+' | head -n1 | cut -d= -f2- || true)"
if [[ -n "${team_id}" ]]; then
  if grep -qE '^ATLAS_ADMIN_TEAM_ID=' .env; then
    sed -i "s|^ATLAS_ADMIN_TEAM_ID=.*|ATLAS_ADMIN_TEAM_ID=${team_id}|" .env
  else
    echo "ATLAS_ADMIN_TEAM_ID=${team_id}" >> .env
  fi

  if ! grep -qE '^NUPHOS_JOIN_TOKEN=nbj_' .env; then
    echo "== 7. Generando join-token para runtime OpenCode =="
    join_out="$(docker compose exec -T backend nuphos-admin join-token --team "${team_id}" --label homelab-opencode)"
    join_tok="$(printf '%s\n' "${join_out}" | grep -oE 'nbj_[A-Za-z0-9_-]+' | head -n1 || true)"
    if [[ -n "${join_tok}" ]]; then
      if grep -qE '^NUPHOS_JOIN_TOKEN=' .env; then
        sed -i "s|^NUPHOS_JOIN_TOKEN=.*|NUPHOS_JOIN_TOKEN=${join_tok}|" .env
      else
        echo "NUPHOS_JOIN_TOKEN=${join_tok}" >> .env
      fi
    fi
  fi

  docker compose up -d backend runtime
fi

echo ""
echo "Listo. Endpoint para Nuphos Desktop/iOS: https://nuphos.${dominio}"
echo "Ultimo paso interactivo (pegar clave de OpenCode Go):"
echo "  cd ${STACK_DIR} && sudo docker compose exec -it runtime opencode auth login"
