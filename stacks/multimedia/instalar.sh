#!/bin/bash
# Homelab: catálogo y descargas para Jellyfin (qBittorrent, Prowlarr, Radarr y
# Sonarr). Sin puertos publicados ni cambios en el firewall o el router.
# 1. Usuario `multimedia` y carpetas. En Películas (del dueño) solo se añade
#    una ACL para `multimedia`: no cambia dueño ni permisos de lo que hay.
# 2. .env con las claves de API (generadas aquí, nunca se muestran).
# 3. Arranca los contenedores y los conecta por API (configurar.py).
# Ejecutar con: sudo bash /opt/homelab/stacks/multimedia/instalar.sh
set -eu

origen=$(cd "$(dirname "$0")" && pwd)
dir=/srv/multimedia
videos=/srv/datos/Videos

echo "== 1. Usuario y carpetas =="
id multimedia >/dev/null 2>&1 || useradd --system --user-group --no-create-home \
  --home-dir /nonexistent --shell /usr/sbin/nologin multimedia
uid=$(id -u multimedia); gid=$(id -g multimedia)
echo "multimedia: $uid:$gid"
install -d -m 755 "$dir"
install -d -m 700 -o multimedia -g multimedia "$dir"/qbittorrent "$dir"/qbittorrent/qBittorrent \
  "$dir"/prowlarr "$dir"/radarr "$dir"/sonarr
install -d -m 755 -o multimedia -g multimedia "$videos"/descargas "$videos"/descargas/peliculas \
  "$videos"/descargas/series "$videos"/descargas/incompletas "$videos"/Series
# Películas es del dueño: Radarr necesita crear carpetas dentro.
setfacl -m "u:multimedia:rwx" -m "d:u:multimedia:rwx" "$videos/Películas"
getfacl -p "$videos/Películas" | grep multimedia

echo; echo "== 2. .env y configuración de qBittorrent =="
if [ ! -f "$dir/.env" ]; then
  umask 077
  { echo "MM_UID=$uid"; echo "MM_GID=$gid"
    for a in PROWLARR RADARR SONARR; do echo "${a}_API=$(openssl rand -hex 16)"; done
  } > "$dir/.env"
  umask 022
  echo "Creado (claves nuevas, sin mostrar)."
fi
chmod 600 "$dir/.env"
conf=$dir/qbittorrent/qBittorrent/qBittorrent.conf
[ -f "$conf" ] || install -m 600 -o multimedia -g multimedia "$origen/qBittorrent.conf" "$conf"
install -m 644 "$origen/compose.yaml" "$dir/compose.yaml"

echo; echo "== 3. Arrancar y conectar =="
docker compose -f "$dir/compose.yaml" up -d 2>&1 | tail -5
python3 -I "$origen/configurar.py"

echo; echo "== 4. Comprobaciones =="
docker compose -f "$dir/compose.yaml" ps --format '{{.Name}} {{.Status}}'
echo "Puertos publicados (debe salir vacío):"
docker compose -f "$dir/compose.yaml" ps --format '{{.Publishers}}' | grep -v '^\[\]$' || true
for c in qbittorrent prowlarr radarr sonarr; do
  echo "$c: usuario $(docker top "$c" -o pid,user | awk 'NR==2{print $2}')"
done
echo "HECHO: piezas conectadas. Los paneles, desde la LAN, cuando se abran con el dueño."
