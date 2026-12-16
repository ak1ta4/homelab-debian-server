#!/usr/bin/env bash
# Homelab: instala/levanta voz-local endurecido.
# - Crea .env (600) sin secretos si no existe.
# - Crea secrets/ (700) con archivos 600 propiedad del UID 10001 de los contenedores:
#   voz_api_token (aleatorio), discord_bot_token (vacio), discord_allowed_user_ids
#   (vacio) y llm_api_key (vacio). No sobrescribe los que ya tengan contenido.
# - Comprueba que exista la red ia-local_default (stacks/ia-local levantado).
set -euo pipefail

if [[ "$(id -u)" -ne 0 ]]; then
  echo "Ejecuta este script con sudo: sudo bash $0" >&2
  exit 1
fi

cd "$(dirname "$0")"

if [[ ! -f .env ]]; then
  cp .env.example .env
  chmod 600 .env
  echo "Creado .env (600, sin secretos)."
else
  if grep -q 'host\.docker\.internal' .env; then
    sed -i 's#http://host\.docker\.internal:11434#http://ia-local:11434#g' .env
    echo "Migrado LLM_API_URL en .env de host.docker.internal a ia-local."
  fi
  if grep -qE '^(DISCORD_BOT_TOKEN|DISCORD_ALLOWED_USER_IDS|LLM_API_KEY|VOZ_API_TOKEN)=.+' .env; then
    echo "AVISO: .env contiene secretos antiguos; pasa su valor a secrets/* y borra esas lineas." >&2
  fi
fi

install -d -m 700 -o root -g root secrets

crear_secreto() {
  local ruta="$1"
  local tipo="$2"
  if [[ "$tipo" == "random" && ! -s "$ruta" ]]; then
    umask 077
    if command -v openssl >/dev/null 2>&1; then
      openssl rand -hex 32 > "$ruta"
    else
      python3 -c 'import secrets; print(secrets.token_hex(32))' > "$ruta"
    fi
  elif [[ "$tipo" == "vacio" && ! -e "$ruta" ]]; then
    umask 077
    : > "$ruta"
  fi
  chown 10001:10001 "$ruta"
  chmod 600 "$ruta"
}

crear_secreto secrets/voz_api_token random
crear_secreto secrets/discord_bot_token vacio
crear_secreto secrets/discord_allowed_user_ids vacio
crear_secreto secrets/llm_api_key vacio

if ! docker network inspect ia-local_default >/dev/null 2>&1; then
  echo "FALLA: no existe la red ia-local_default." >&2
  echo "Levanta primero stacks/ia-local (Ollama) o cambia LLM_API_URL en .env a un proveedor externo." >&2
  exit 1
fi

docker compose up -d --build
docker compose ps

echo ""
echo "Motor de voz local listo en http://127.0.0.1:8120/health (endpoints /v1/audio/* con Bearer)."
echo "Para activar el bot de Discord, rellena estos archivos (600) y reinicia voz-discord:"
echo "  secrets/discord_bot_token"
echo "  secrets/discord_allowed_user_ids"
echo "  secrets/llm_api_key (opcional si usas Ollama local)"
echo "  sudo docker compose up -d voz-discord"
