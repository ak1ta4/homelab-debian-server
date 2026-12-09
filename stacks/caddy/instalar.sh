#!/bin/bash
# Homelab: instala Caddy con DNS-01 de Cloudflare en /srv/caddy (puertos 80/443)
# y mueve el panel propio a 127.0.0.1:8800 detrás de Caddy.
# No toca SSH, UFW (usa las reglas 80/443 existentes), Tailscale ni datos de servicios.
# Uso: sudo bash /home/homelab-agent/homelab-agy/stacks/caddy/instalar.sh
set -euo pipefail

[ "$(id -u)" = 0 ] || { echo "FALLA: ejecútalo con sudo."; exit 1; }

ORIGEN=$(cd "$(dirname "$0")" && pwd)
SRV=/srv/caddy
DROPIN_DIR=/etc/systemd/system/homelab-panel.service.d
DROPIN="$DROPIN_DIR/detras-de-caddy.conf"
VW_ENV=/srv/vaultwarden/.env
FECHA=$(date +%Y%m%d)

revertir_panel() {
    echo "Revirtiendo el panel propio al 443..."
    docker compose -f "$SRV/compose.yaml" down >/dev/null 2>&1 || true
    rm -f "$DROPIN"
    systemctl daemon-reload
    systemctl restart homelab-panel.service
}

echo "== 1. Usuario y carpetas =="
id caddy >/dev/null 2>&1 || adduser --system --group --no-create-home --home /nonexistent caddy >/dev/null
CADDY_UID=$(id -u caddy)
CADDY_GID=$(id -g caddy)
install -d -m 755 -o root -g root "$SRV"
install -d -m 700 -o caddy -g caddy "$SRV/data" "$SRV/config"
install -m 644 "$ORIGEN/Dockerfile" "$SRV/Dockerfile"
install -m 644 "$ORIGEN/compose.yaml" "$SRV/compose.yaml"
install -m 640 -o root -g caddy "$ORIGEN/Caddyfile" "$SRV/Caddyfile"

echo "== 2. Dominio y token de Cloudflare =="
if [ -f "$SRV/.env" ]; then
    DOMINIO=$(awk -F= '$1=="DOMINIO"{print $2}' "$SRV/.env")
    echo "Usando el .env existente para el dominio: $DOMINIO"
else
    read -r -p "Dominio (ejemplo: ejemplo.com): " DOMINIO
    [ -n "$DOMINIO" ] || { echo "FALLA: dominio vacío."; exit 1; }
    read -r -s -p "Token de API de Cloudflare (no se muestra): " CF_TOKEN
    echo
    [ -n "$CF_TOKEN" ] || { echo "FALLA: token vacío."; exit 1; }
    (
        umask 077
        printf 'CADDY_UID=%s\nCADDY_GID=%s\nDOMINIO=%s\nCLOUDFLARE_API_TOKEN=%s\n' \
            "$CADDY_UID" "$CADDY_GID" "$DOMINIO" "$CF_TOKEN" > "$SRV/.env"
    )
    unset CF_TOKEN
    echo "Guardado /srv/caddy/.env (permisos 600)."
fi

echo "== 3. Compilar imagen de Caddy con caddy-dns/cloudflare =="
docker compose -f "$SRV/compose.yaml" build

echo "== 4. Mover panel propio a 127.0.0.1:8800 =="
install -d -m 755 "$DROPIN_DIR"
cat > "$DROPIN" <<'EOF'
[Service]
Environment=PANEL_IP=127.0.0.1
Environment=PANEL_PUERTO=8800
Environment=PANEL_REDIRECCION=0
EOF
systemctl daemon-reload
systemctl restart homelab-panel.service

for _ in $(seq 20); do
    curl -sk -o /dev/null --max-time 2 https://127.0.0.1:8800/entrar && break
    sleep 1
done
if ! curl -sk -o /dev/null --max-time 2 https://127.0.0.1:8800/entrar; then
    echo "FALLA: el panel propio no responde en 127.0.0.1:8800."
    revertir_panel
    exit 1
fi
echo "BIEN: panel propio escuchando en 127.0.0.1:8800"

echo "== 5. Arrancar o recargar Caddy =="
docker compose -f "$SRV/compose.yaml" up -d --force-recreate

echo "Esperando a que Caddy responda con certificado válido..."
ok_tls=0
for _ in $(seq 45); do
    if curl -s --max-time 3 --resolve "homelab.${DOMINIO}:443:127.0.0.1" \
        "https://homelab.${DOMINIO}/entrar" -o /dev/null 2>/dev/null; then
        ok_tls=1
        break
    fi
    sleep 2
done

if [ "$ok_tls" != 1 ]; then
    echo "FALLA: Caddy no obtuvo certificado válido a tiempo. Últimos logs:"
    docker logs --tail 30 caddy || true
    revertir_panel
    exit 1
fi

echo "== 6. Actualizar DOMAIN de Vaultwarden y accesos del panel =="
if [ -f "$VW_ENV" ]; then
    [ -f "${VW_ENV}.bak-${FECHA}" ] || cp -p "$VW_ENV" "${VW_ENV}.bak-${FECHA}"
    sed -i "s|^VAULTWARDEN_DOMINIO=.*|VAULTWARDEN_DOMINIO=https://vault.${DOMINIO}|" "$VW_ENV"
    docker compose -f /srv/vaultwarden/compose.yaml up -d >/dev/null
    for _ in $(seq 20); do
        curl -s -o /dev/null --max-time 2 http://127.0.0.1:8000/alive && break
        sleep 1
    done
fi

PANEL_SERVICIOS_SRC="$ORIGEN/../panel/servicios.json"
PANEL_SERVICIOS_DST="/usr/local/lib/homelab-panel/servicios.json"
if [ -f "$PANEL_SERVICIOS_SRC" ] && [ -d /usr/local/lib/homelab-panel ]; then
    python3 - "$PANEL_SERVICIOS_SRC" "$PANEL_SERVICIOS_DST" "$DOMINIO" <<'PY'
import json, sys
src, dst, dom = sys.argv[1], sys.argv[2], sys.argv[3]
with open(src) as f:
    grupos = json.load(f)
for g in grupos:
    for s in g["servicios"]:
        if "url" in s:
            s["url"] = s["url"].replace("{dominio}", dom)
with open(dst, "w") as f:
    json.dump(grupos, f, ensure_ascii=False, indent=1)
PY
    chmod 644 "$PANEL_SERVICIOS_DST"
    systemctl restart homelab-panel.service
    for _ in $(seq 15); do
        curl -sk -o /dev/null --max-time 2 https://127.0.0.1:8800/entrar && break
        sleep 1
    done
fi

echo "== 7. Pruebas =="
fallos=0
comprueba() { if [ "$2" = "$3" ]; then echo "BIEN: $1"; else echo "MAL: $1 (sale $2, debía $3)"; fallos=1; fi; }
codigo() { curl -s -o /dev/null -w '%{http_code}' --max-time 5 --resolve "$1:443:127.0.0.1" "https://$1$2"; }

comprueba "Caddy corre como caddy" "$(docker top caddy -o pid,user | awk 'NR==2{print $2}')" "caddy"
comprueba "panel (homelab.$DOMINIO)" "$(codigo "homelab.${DOMINIO}" "/entrar")" "200"
comprueba "Vaultwarden (vault.$DOMINIO)" "$(codigo "vault.${DOMINIO}" "/alive")" "200"
comprueba "Jellyfin (jellyfin.$DOMINIO)" "$(codigo "jellyfin.${DOMINIO}" "/health")" "200"
comprueba "Immich (fotos.$DOMINIO)" "$(codigo "fotos.${DOMINIO}" "/api/server/ping")" "200"
comprueba "Obsidian (obsidian.$DOMINIO)" "$(codigo "obsidian.${DOMINIO}" "/_up")" "200"
comprueba "AdGuard (adguard.$DOMINIO)" "$(codigo "adguard.${DOMINIO}" "/login.html")" "200"
comprueba "Beszel (beszel.$DOMINIO)" "$(codigo "beszel.${DOMINIO}" "/")" "200"
comprueba "Dozzle (dozzle.$DOMINIO)" "$(codigo "dozzle.${DOMINIO}" "/healthcheck")" "200"
comprueba "Syncthing (syncthing.$DOMINIO)" "$(codigo "syncthing.${DOMINIO}" "/rest/noauth/health")" "200"
comprueba "Wazuh (wazuh.$DOMINIO)" "$(codigo "wazuh.${DOMINIO}" "/")" "302"
comprueba "HTTP 80 redirige a HTTPS" \
    "$(curl -s -o /dev/null -w '%{http_code}' -H "Host: homelab.${DOMINIO}" "http://127.0.0.1:80/entrar")" "308"

if [ "$fallos" != 0 ]; then
    echo "FALLA: alguna prueba falló. Revisa: sudo docker logs caddy"
    exit 1
fi

echo "HECHO: todos los servicios activos por HTTPS en *.${DOMINIO}."
