#!/bin/bash
# Homelab: instala el bloqueo de IPs maliciosas de Spamhaus DROP en una tabla
# nftables propia (inet homelab_spamhaus). No toca UFW, DOCKER-USER ni el filtro del agente.
# Solo bloquea prefijos IPv4 globales de Spamhaus (nunca LAN ni Tailscale).
# Uso: sudo bash /opt/homelab/stacks/spamhaus/instalar.sh
set -euo pipefail

[ "$(id -u)" = 0 ] || { echo "FALLA: ejecútalo con sudo."; exit 1; }

ORIGEN=$(cd "$(dirname "$0")" && pwd)
LIB=/usr/local/lib/homelab-spamhaus

install -d -m 755 "$LIB" /var/lib/homelab-spamhaus
install -m 755 "$ORIGEN/actualizar.py" "$LIB/actualizar.py"
install -m 644 "$ORIGEN/homelab-spamhaus.service" "$ORIGEN/homelab-spamhaus.timer" /etc/systemd/system/

systemctl daemon-reload
systemctl enable -q homelab-spamhaus.service homelab-spamhaus.timer
systemctl start homelab-spamhaus.service
systemctl start homelab-spamhaus.timer

echo "== Pruebas =="
nft list table inet homelab_spamhaus >/dev/null && echo "BIEN: tabla inet homelab_spamhaus cargada"
n=$(python3 -c 'import json; d=json.load(open("/var/lib/homelab-spamhaus/resultado.json")); print(d["redes"] if d["ok"] else 0)')
[ "$n" -ge 500 ] && echo "BIEN: $n redes IPv4 de Spamhaus DROP activas" || { echo "MAL: solo $n redes"; exit 1; }
curl -s -o /dev/null -m 10 https://deb.debian.org/ && echo "BIEN: salida a internet normal funciona"
echo "HECHO: Spamhaus DROP activo (actualización diaria a las 06:15)."
