#!/bin/bash
# Homelab: quita los avisos del sistema (Fase 5.2, parte D).
# Borra el token y la ping URL del servidor; en el gestor de contraseñas siguen.
# Ejecutar con: sudo bash /opt/homelab/stacks/avisos/desinstalar.sh
set -u
systemctl disable --now homelab-avisos.timer homelab-avisos-arranque.service
systemctl stop homelab-avisos.service homelab-avisos-recolector.service
rm -f /etc/systemd/system/homelab-avisos-recolector.service \
  /etc/systemd/system/homelab-avisos.service \
  /etc/systemd/system/homelab-avisos-arranque.service \
  /etc/systemd/system/homelab-avisos.timer \
  /etc/tmpfiles.d/homelab-avisos.conf
systemctl daemon-reload
rm -rf /usr/local/lib/homelab-avisos /etc/homelab/avisos /run/homelab-avisos /var/lib/homelab-avisos
deluser --system homelab-avisos
echo "HECHO: avisos del sistema quitados. Borra el check 'avisos' en Healthchecks si ya no se usa."
