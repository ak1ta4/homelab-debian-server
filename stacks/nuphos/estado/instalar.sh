#!/usr/bin/env bash
set -euo pipefail

if [[ "$(id -u)" -ne 0 ]]; then
  echo "Ejecuta este script con sudo: sudo bash $0" >&2
  exit 1
fi

DIR="$(cd "$(dirname "$0")" && pwd)"

install -d -m 755 /var/lib/homelab-estado
install -m 755 "${DIR}/generar-snapshot.py" /usr/local/bin/homelab-estado-snapshot
install -m 644 "${DIR}/homelab-estado-snapshot.service" /etc/systemd/system/homelab-estado-snapshot.service
install -m 644 "${DIR}/homelab-estado-snapshot.timer" /etc/systemd/system/homelab-estado-snapshot.timer

systemctl daemon-reload
systemctl enable --now homelab-estado-snapshot.timer
systemctl start homelab-estado-snapshot.service

python3 -m json.tool /var/lib/homelab-estado/snapshot.json >/dev/null
echo "Snapshot generado y verificado en /var/lib/homelab-estado/snapshot.json"
