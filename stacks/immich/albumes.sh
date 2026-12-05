#!/bin/bash
# Homelab: álbumes por carpeta en Immich (immich-folder-album-creator).
# 1. Crea una clave de API solo para esto, si no existe: la genera aquí, la
#    guarda en /srv/immich/albumes.clave (de immich, 400) y en Immich solo su
#    huella SHA-256, como hace Immich. Nunca se muestra. Se ve y se revoca en
#    la app: Ajustes de la cuenta > Claves de API.
# 2. Pasada de prueba (no cambia nada) para ver qué álbumes saldrían.
# 3. Con --crear: arranca el servicio, que crea los álbumes y repasa cada hora.
# Ejecutar con: sudo bash /opt/homelab/stacks/immich/albumes.sh [--crear]
set -eu

origen=$(cd "$(dirname "$0")" && pwd)
dir=/srv/immich
clave=$dir/albumes.clave
nombre="homelab: álbumes por carpeta"
# Solo lo que necesita para crear álbumes y añadirles fotos; sin borrar ni compartir.
permisos="{asset.read,album.create,album.read,album.update,albumAsset.create,user.read}"
psql() { docker exec -i immich_postgres psql -U postgres -d immich -At -v ON_ERROR_STOP=1 "$@"; }
. <(grep -E '^IMMICH_(UID|GID)=' "$dir/.env")

echo "== 1. Clave de API =="
install -m 644 "$origen/compose.yaml" "$dir/compose.yaml"
if [ -s "$clave" ] && [ "$(psql -c "select count(*) from api_key where name = '$nombre'")" = 1 ]; then
  echo "Ya existe."
else
  dueno=$(psql -c 'select "ownerId" from library limit 1')
  [ -n "$dueno" ] || { echo "No hay biblioteca externa en Immich."; exit 1; }
  psql -c "delete from api_key where name = '$nombre'" >/dev/null
  umask 077
  huella=$(python3 -I - "$clave" <<'PY'
import base64, hashlib, os, re, sys
# Como Immich: 32 bytes al azar en base64, sin símbolos.
clave = re.sub(r"\W", "", base64.b64encode(os.urandom(32)).decode())
with open(sys.argv[1], "w") as f:
    f.write(clave)
print(hashlib.sha256(clave.encode()).hexdigest())
PY
)
  chown "$IMMICH_UID:$IMMICH_GID" "$clave"; chmod 400 "$clave"
  psql -c "insert into api_key (name, key, \"userId\", permissions)
           values ('$nombre', decode('$huella', 'hex'), '$dueno', '$permisos')" >/dev/null
  echo "Creada (permisos: $permisos)."
fi
# Que la clave funciona, sin mostrarla: la API debe dar 200 con ella.
codigo=$(docker run --rm --network immich_default -v "$clave:/clave:ro" --user "$IMMICH_UID" \
  --entrypoint sh docker.io/salvoxia/immich-folder-album-creator:2.0.3 -c \
  'python3 -c "import urllib.request as u; r=u.Request(\"http://immich-server:2283/api/users/me\", headers={\"x-api-key\": open(\"/clave\").read()}); print(u.urlopen(r).status)"')
echo "La API responde con la clave: $codigo"
[ "$codigo" = 200 ]

echo; echo "== 2. Prueba (no cambia nada) =="
docker compose -f "$dir/compose.yaml" run --rm -e CRON_EXPRESSION= -e UNATTENDED=0 albumes 2>&1 \
  | grep -vE '^\s*$' | tail -40

if [ "${1:-}" = --crear ]; then
  echo; echo "== 3. Crear los álbumes =="
  docker compose -f "$dir/compose.yaml" run --rm -e CRON_EXPRESSION= -e UNATTENDED=1 albumes 2>&1 \
    | grep -vE '^\s*$' | tail -25
  docker compose -f "$dir/compose.yaml" up -d albumes
  psql -c "select count(*) || ' álbumes' from album where \"deletedAt\" is null"
  echo "HECHO: álbumes creados; se repasa cada hora a y 20."
fi
