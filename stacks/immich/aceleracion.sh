#!/bin/bash
# Homelab: Immich convierte los vídeos con la gráfica AMD (VAAPI) en vez de
# con la CPU. Solo la codificación, como recomienda Immich por defecto.
# 1. Añade RENDER_GID a .env y pone el compose del repositorio (renderD128).
# 2. Cambia el ajuste ffmpeg.accel a "vaapi" (lo mismo que en Administración >
#    Ajustes > Conversión de vídeo > Aceleración por hardware) y reinicia Immich.
# 3. Prueba ffmpeg con VAAPI dentro de Immich, con un vídeo real. Si falla,
#    vuelve a "disabled" (la CPU).
# Revertir: el ajuste a "disabled" en esa misma pantalla.
# Ejecutar con: sudo bash /opt/homelab/stacks/immich/aceleracion.sh
set -eu

origen=$(cd "$(dirname "$0")" && pwd)
dir=/srv/immich
psql() { docker exec -i immich_postgres psql -U postgres -d immich -At -v ON_ERROR_STOP=1 "$@"; }

echo "== 1. Compose y .env =="
gid=$(getent group render | cut -d: -f3)
grep -q '^RENDER_GID=' "$dir/.env" || echo "RENDER_GID=$gid" >> "$dir/.env"
install -m 644 "$origen/compose.yaml" "$dir/compose.yaml"

ajuste() {
  psql -c "update system_metadata set value = jsonb_set(value, '{ffmpeg}',
           coalesce(value->'ffmpeg', '{}'::jsonb) || '{\"accel\": \"$1\"}')
           where key = 'system-config'" >/dev/null
  docker compose -f "$dir/compose.yaml" up -d --force-recreate immich-server 2>&1 | tail -1
  for i in $(seq 60); do
    [ "$(docker inspect -f '{{.State.Health.Status}}' immich_server)" = healthy ] && return; sleep 5
  done
}

echo; echo "== 2. Ajuste y reinicio =="
ajuste vaapi
psql -c "select value->'ffmpeg' from system_metadata where key = 'system-config'"

echo; echo "== 3. Prueba con un vídeo real, dentro de Immich (5 s, sin guardar nada) =="
video=$(psql -c "select \"originalPath\" from asset where type = 'VIDEO' and \"deletedAt\" is null order by \"createdAt\" desc limit 1")
if docker exec immich_server ffmpeg -hide_banner -init_hw_device vaapi=va:/dev/dri/renderD128 \
     -filter_hw_device va -i "$video" -t 5 -vf "scale=-2:720,format=nv12,hwupload" \
     -c:v h264_vaapi -an -f null - 2>&1 | tee /dev/stderr | grep -q 'Video: h264.*vaapi'; then
  echo "PRUEBA BIEN"
else
  echo "LA PRUEBA FALLA: vuelvo a convertir con la CPU."
  ajuste disabled
  exit 1
fi
echo "HECHO: los vídeos nuevos se convierten con la AMD."
