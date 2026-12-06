#!/bin/bash
# Homelab: Vaultwarden en /srv/vaultwarden, servido a la tailnet por Tailscale
# Serve en https://<nombre del servidor en la tailnet>:9443. Como root:
#   bash instalar.sh altas   abre el alta de cuentas (solo para crear la del dueño)
#   bash instalar.sh         la deja cerrada (lo normal)
# Antes: certificados HTTPS activados en la consola de Tailscale y el puerto
# tcp:9443 permitido en su política. Para quitarlo, ver la guía (paso 7).
set -eu
cd "$(dirname "$0")"
srv=/srv/vaultwarden
local_=8000
tailnet=9443
altas=false
[ "${1:-}" = altas ] && altas=true
fallos=0
bien() { echo "BIEN: $1"; }
mal() { echo "MAL: $1"; fallos=$((fallos + 1)); }

echo "== Tailscale =="
estado=$(tailscale status --json)
nombre=$(printf '%s' "$estado" | python3 -c 'import json,sys; print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))')
printf '%s' "$estado" | python3 -c 'import json,sys; sys.exit(0 if json.load(sys.stdin).get("CertDomains") else 1)' \
  || { echo "Faltan los certificados HTTPS de Tailscale (consola, DNS, HTTPS Certificates)."; exit 1; }
echo "Nombre: $nombre"

echo "== Usuario, carpetas y .env =="
id vaultwarden >/dev/null 2>&1 || adduser --system --group --no-create-home --home /nonexistent vaultwarden >/dev/null
install -d -m 755 -o root -g root "$srv"
install -d -m 700 -o vaultwarden -g vaultwarden "$srv/datos"
install -m 644 compose.yaml "$srv/compose.yaml"
(
  umask 077
  printf 'VAULTWARDEN_UID=%s\nVAULTWARDEN_GID=%s\nVAULTWARDEN_DOMINIO=https://%s:%s\nVAULTWARDEN_ALTAS=%s\n' \
    "$(id -u vaultwarden)" "$(id -g vaultwarden)" "$nombre" "$tailnet" "$altas" > "$srv/.env.nuevo"
  mv "$srv/.env.nuevo" "$srv/.env"
)

echo "== Contenedor =="
docker compose -f "$srv/compose.yaml" up -d --quiet-pull
for _ in $(seq 60); do
  [ "$(docker inspect -f '{{.State.Health.Status}}' vaultwarden)" = healthy ] && break
  sleep 2
done

echo "== Tailscale Serve =="
tailscale serve status | grep -q ":$tailnet" \
  || tailscale serve --bg --https="$tailnet" "http://127.0.0.1:$local_"

echo; echo "== Pruebas =="
[ "$(docker inspect -f '{{.State.Health.Status}}' vaultwarden)" = healthy ] \
  && bien "contenedor sano" || mal "el contenedor no está sano"
[ "$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$local_/alive")" = 200 ] \
  && bien "responde en 127.0.0.1:$local_" || mal "no responde en 127.0.0.1:$local_"
[ "$(ss -tlnH "sport = :$local_" | awk '{print $4}' | sort -u)" = "127.0.0.1:$local_" ] \
  && bien "solo escucha en 127.0.0.1" || mal "escucha fuera de 127.0.0.1"
curl -s "http://127.0.0.1:$local_/admin" | grep -q 'admin panel is disabled' \
  && bien "página /admin desactivada" || mal "la página /admin no está desactivada"
registro=$(curl -s -X POST -H 'Content-Type: application/json' \
  -d '{"email":"prueba@ejemplo.invalid","name":"prueba","receiveMarketingEmails":false}' \
  "http://127.0.0.1:$local_/identity/accounts/register/send-verification-email")
if [ "$altas" = true ]; then
  ! grep -q 'Registration not allowed' <<<"$registro" && bien "alta de cuentas ABIERTA (ciérrala al crear la tuya)" \
    || mal "el alta de cuentas sigue cerrada"
else
  grep -q 'Registration not allowed' <<<"$registro" && bien "alta de cuentas cerrada" \
    || mal "el alta de cuentas está abierta"
fi
servir=$(tailscale serve status)
grep -q ":$tailnet (tailnet only)" <<<"$servir" && grep -q "proxy http://127.0.0.1:$local_" <<<"$servir" \
  && bien "Tailscale Serve en el $tailnet, solo para la tailnet" || mal "Tailscale Serve no está como debe"
grep -q -i funnel <<<"$servir" && mal "aparece Funnel: revisa tailscale serve status" || bien "sin Funnel"

echo
[ "$fallos" = 0 ] && echo "HECHO: https://$nombre:$tailnet" || { echo "$fallos prueba(s) fallida(s)"; exit 1; }
