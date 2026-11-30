#!/bin/bash
# Homelab: quita los avisos del sistema, el bot de consultas y el informe
# diario (Fase 5.2, D, E y F).
# Borra el token, la ping URL y la clave de AdGuard del servidor (el token y la
# URL siguen en el gestor de contraseñas). No toca las actualizaciones automáticas (56 y 57 en
# /etc/apt/apt.conf.d) ni el usuario "informe" de AdGuard: ver la guía.
# Ejecutar con: sudo bash /opt/homelab/stacks/avisos/desinstalar.sh
set -u
systemctl disable --now homelab-bot.service homelab-avisos-recolector.timer \
  homelab-avisos.timer homelab-avisos-arranque.service homelab-informe.timer
systemctl stop homelab-avisos.service homelab-avisos-recolector.service \
  homelab-informe.service homelab-informe-recolector.service
rm -f /etc/systemd/system/homelab-avisos-recolector.service \
  /etc/systemd/system/homelab-avisos-recolector.timer \
  /etc/systemd/system/homelab-bot.service \
  /etc/systemd/system/homelab-informe.service \
  /etc/systemd/system/homelab-informe-recolector.service \
  /etc/systemd/system/homelab-informe.timer \
  /etc/systemd/system/homelab-avisos.service \
  /etc/systemd/system/homelab-avisos-arranque.service \
  /etc/systemd/system/homelab-avisos.timer \
  /etc/tmpfiles.d/homelab-avisos.conf
systemctl daemon-reload
rm -rf /usr/local/lib/homelab-avisos /etc/homelab/avisos /run/homelab-avisos /var/lib/homelab-avisos
deluser --system homelab-avisos
echo "HECHO: avisos del sistema quitados. Borra el check 'avisos' en Healthchecks si ya no se usa."
