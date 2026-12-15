#!/usr/bin/env bash
set -euo pipefail

if [[ "$(id -u)" -ne 0 ]]; then
  echo "Ejecuta este script con sudo: sudo bash $0" >&2
  exit 1
fi

cd "$(dirname "$0")"

if [[ ! -f .env ]]; then
  cp .env.example .env
  chmod 600 .env
  echo "Creado .env (permisos 600). Rellena DISCORD_BOT_TOKEN y DISCORD_ALLOWED_USER_IDS cuando quieras activar el bot de VC."
fi

docker compose up -d --build
docker compose ps

echo ""
echo "Motor de voz local listo en http://127.0.0.1:8120/health"
echo "Endpoints OpenAI-compatible para el plan Jarvis:"
echo "  POST http://127.0.0.1:8120/v1/audio/transcriptions"
echo "  POST http://127.0.0.1:8120/v1/audio/speech"
