#!/bin/bash
# Instala el drop automático de torrents (stack multimedia). Como root:
#   sudo bash instalar-torrent-drop.sh
set -eu
origen="$(cd "$(dirname "$0")" && pwd)"
destino=/srv/multimedia/torrent-drop

mkdir -p "$destino"
install -m 755 "$origen/drop-torrent.sh" "$destino/drop-torrent.sh"
install -m 644 "$origen/homelab-torrent-drop.path" /etc/systemd/system/homelab-torrent-drop.path
install -m 644 "$origen/homelab-torrent-drop.service" /etc/systemd/system/homelab-torrent-drop.service

# Credenciales del WebUI de qBittorrent, solo para root (600).
if [ ! -f /etc/homelab-torrent-drop.env ]; then
    install -m 600 /dev/null /etc/homelab-torrent-drop.env
    printf 'QB_HOST=172.30.0.13\nQB_USER=admin\nQB_PASS=adminadmin\n' > /etc/homelab-torrent-drop.env
    echo "BIEN: creada /etc/homelab-torrent-drop.env (cambia QB_PASS si cambias la contraseña de qBittorrent)"
fi

systemctl daemon-reload
systemctl reset-failed homelab-torrent-drop.service 2>/dev/null || true
systemctl enable --now homelab-torrent-drop.path
echo "BIEN: homelab-torrent-drop.path $(systemctl is-active homelab-torrent-drop.path)"