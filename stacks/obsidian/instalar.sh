#!/bin/bash
# Homelab: CouchDB para Obsidian (Self-hosted LiveSync) en /srv/obsidian,
# servido a la tailnet por Tailscale Serve en https://<nombre en la tailnet>:6984.
# Como root:
#   bash instalar.sh
# Antes: certificados HTTPS activados en Tailscale (ya lo están, por Vaultwarden)
# y el puerto tcp:6984 permitido en su política. Se puede repetir: no borra nada.
# Para quitarlo, ver la guía (docs/05-servicios/05-obsidian.md, paso 7).
set -eu
cd "$(dirname "$0")"
srv=/srv/obsidian
secretos=/etc/homelab/obsidian
local_=5984
tailnet=6984
fallos=0
bien() { echo "BIEN: $1"; }
mal() { echo "MAL: $1"; fallos=$((fallos + 1)); }

echo "== Tailscale =="
estado=$(tailscale status --json)
nombre=$(printf '%s' "$estado" | python3 -c 'import json,sys; print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))')
printf '%s' "$estado" | python3 -c 'import json,sys; sys.exit(0 if json.load(sys.stdin).get("CertDomains") else 1)' \
  || { echo "Faltan los certificados HTTPS de Tailscale (consola, DNS, HTTPS Certificates)."; exit 1; }
echo "Nombre: $nombre"

echo "== Usuario, carpetas y contraseñas =="
id obsidian >/dev/null 2>&1 || adduser --system --group --no-create-home --home /nonexistent obsidian >/dev/null
uid=$(id -u obsidian); gid=$(id -g obsidian)
install -d -m 755 -o root -g root "$srv"
install -d -m 700 -o obsidian -g obsidian "$srv/datos" "$srv/config"
install -m 644 compose.yaml "$srv/compose.yaml"
cambio=no
cmp -s livesync.ini "$srv/config/livesync.ini" || cambio=si
install -m 640 -o obsidian -g obsidian livesync.ini "$srv/config/livesync.ini"
install -d -m 700 -o root -g root "$secretos"
(
  umask 077
  [ -s "$secretos/clave" ] || python3 -c 'import secrets; print(secrets.token_urlsafe(24))' > "$secretos/clave"
  printf 'OBSIDIAN_UID=%s\nOBSIDIAN_GID=%s\n' "$uid" "$gid" > "$srv/.env.nuevo"
  mv "$srv/.env.nuevo" "$srv/.env"
  # La cuenta obsidian va en el último .ini: CouchDB cifra la contraseña al
  # arrancar y la reescribe en ese mismo archivo. Solo la primera vez.
  if [ ! -s "$srv/config/zz-local.ini" ]; then
    printf '; Lo mantiene CouchDB: la cuenta (cifrada), uuid y secreto.\n[admins]\nobsidian = %s\n' \
      "$(cat "$secretos/clave")" > "$srv/config/zz-local.ini"
  fi
)
chown obsidian:obsidian "$srv/config/zz-local.ini"; chmod 600 "$srv/config/zz-local.ini"
echo "bien"

echo "== Contenedor =="
docker compose -f "$srv/compose.yaml" up -d --quiet-pull
# Un livesync.ini nuevo solo se lee al arrancar.
[ "$cambio" = si ] && docker restart obsidian-couchdb >/dev/null && echo "reiniciado por la configuración nueva"
for _ in $(seq 60); do
  [ "$(docker inspect -f '{{.State.Health.Status}}' obsidian-couchdb 2>/dev/null)" = healthy ] && break
  sleep 2
done

echo "== Base y usuario, y comprobaciones =="
python3 -I preparar.py || fallos=$((fallos + 1))
[ "$(docker inspect -f '{{.State.Health.Status}}' obsidian-couchdb)" = healthy ] && bien "contenedor sano" || mal "contenedor sin sanar"
escucha=$(ss -Hltn "sport = :$local_" | awk '{print $4}' | sort -u | tr '\n' ' ')
[ "$escucha" = "127.0.0.1:$local_ " ] && bien "solo escucha en 127.0.0.1:$local_" || mal "escucha en: $escucha"

echo "== Tailscale Serve =="
if ! tailscale serve status 2>/dev/null | grep -q ":$tailnet "; then
  tailscale serve --bg --https="$tailnet" "http://127.0.0.1:$local_" >/dev/null
fi
servir=$(tailscale serve status 2>/dev/null)
printf '%s' "$servir" | grep -A1 ":$tailnet (tailnet only)" | grep -q "proxy http://127.0.0.1:$local_" \
  && bien "el $tailnet va a la tailnet (tailnet only) y llega a CouchDB" || mal "Tailscale Serve no está como debe"
printf '%s' "$servir" | grep -q -i funnel && mal "hay Funnel: algo sale a internet" || bien "sin Funnel"

echo
if [ "$fallos" -eq 0 ]; then
  echo "HECHO: servidor de LiveSync en https://$nombre:$tailnet, base obsidian, usuario obsidian."
  echo "Su contraseña: sudo cat $secretos/clave (guárdala en Vaultwarden)."
else
  echo "$fallos comprobaciones fallidas."
  exit 1
fi
