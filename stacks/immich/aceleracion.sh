#!/bin/bash
# Homelab: Immich convierte los vídeos con la gráfica AMD (VAAPI) en vez de
# con la CPU. Solo la codificación, como recomienda Immich por defecto.
# 1. Añade RENDER_GID a .env y pone el compose del repositorio (renderD128).
# 2. Prueba ffmpeg con VAAPI dentro de la imagen, con un vídeo real.
# 3. Cambia el ajuste ffmpeg.accel a "vaapi" (lo mismo que en Administración >
#    Ajustes > Conversión de vídeo > Aceleración por hardware) y reinicia Immich.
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
. <(grep -E '^(IMMICH_UID|IMMICH_VERSION)=' "$dir/.env")

echo; echo "== 2. Prueba con un vídeo real (5 s, a /tmp del contenedor) =="
video=$(psql -c "select \"originalPath\" from asset where type = 'VIDEO' and \"deletedAt\" is null order by \"createdAt\" desc limit 1")
docker run --rm --device /dev/dri/renderD128 --group-add "$gid" --user "$IMMICH_UID" \
  -v /srv/datos/archivos/pc/imagenes:/mnt/pc-imagenes:ro -v /srv/datos/immich:/data:ro \
  --entrypoint ffmpeg "ghcr.io/immich-app/immich-server:$IMMICH_VERSION" -hide_banner \
  -init_hw_device vaapi=va:/dev/dri/renderD128 -filter_hw_device va -i "$video" -t 5 \
  -vf "scale=-2:720,format=nv12,hwupload" -c:v h264_vaapi -an -f null - 2>&1 \
  | grep -E 'h264_vaapi|frame=' | tail -2
echo "PRUEBA BIEN"

echo; echo "== 3. Ajuste y reinicio =="
psql -c "update system_metadata set value = jsonb_set(value, '{ffmpeg}',
         coalesce(value->'ffmpeg', '{}'::jsonb) || '{\"accel\": \"vaapi\"}')
         where key = 'system-config'" >/dev/null
psql -c "select value->'ffmpeg' from system_metadata where key = 'system-config'"
docker compose -f "$dir/compose.yaml" up -d
for i in $(seq 60); do
  [ "$(docker inspect -f '{{.State.Health.Status}}' immich_server)" = healthy ] && break; sleep 5
done
docker inspect -f '{{.State.Health.Status}}' immich_server
docker exec immich_server ls -l /dev/dri/
echo "HECHO: los vídeos nuevos se convierten con la AMD."
