#!/bin/bash
# Homelab: desactiva y borra la tabla nftables de Spamhaus DROP.
# Uso: sudo bash /opt/homelab/stacks/spamhaus/quitar.sh
set -euo pipefail

[ "$(id -u)" = 0 ] || { echo "FALLA: ejecútalo con sudo."; exit 1; }

systemctl disable --now homelab-spamhaus.timer homelab-spamhaus.service >/dev/null 2>&1 || true
rm -f /etc/systemd/system/homelab-spamhaus.service /etc/systemd/system/homelab-spamhaus.timer
systemctl daemon-reload
nft delete table inet homelab_spamhaus 2>/dev/null || true
rm -f /etc/homelab/spamhaus.nft
echo "HECHO: Spamhaus DROP desactivado y tabla borrada."
