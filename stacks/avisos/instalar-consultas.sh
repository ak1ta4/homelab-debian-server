#!/bin/bash
# Homelab: consultas al bot de Telegram (Fase 5.2, parte E), sobre los avisos
# ya instalados con instalar.sh.
# - Actualiza los scripts desde el repositorio revisado y añade el bot
#   (homelab-bot.service) y el recolector cada minuto.
# - Solo contesta al usuario de Telegram que se indique (el del dueño).
# - Prueba las órdenes sin Telegram y pide confirmación antes de activar.
# Ejecutar con: sudo bash /opt/homelab/stacks/avisos/instalar-consultas.sh
set -eu

origen=$(cd "$(dirname "$0")" && pwd)
lib=/usr/local/lib/homelab-avisos
conf=/etc/homelab/avisos/avisos.conf
nuevas="homelab-bot.service homelab-avisos-recolector.timer"

[ -f "$conf" ] && [ -d "$lib" ] || { echo "Primero instalar.sh: no toco nada."; exit 1; }
for u in $nuevas; do
  [ -e "/etc/systemd/system/$u" ] && { echo "Ya existe $u: no toco nada."; exit 1; }
done

echo "== Datos =="
if grep -q '^USUARIO_DUENO=' "$conf"; then
  grep '^USUARIO_DUENO=' "$conf"
else
  read -r -p "Tu ID de usuario de Telegram (el del chat privado, sin -): " dueno
  [[ "$dueno" =~ ^[0-9]+$ ]] || { echo "No parece un ID de usuario."; exit 1; }
  read -r -p "Otra vez, para comprobarlo: " otra
  [ "$dueno" = "$otra" ] || { echo "No coinciden: no toco nada."; exit 1; }
  cp -a "$conf" "$conf.bak-$(date +%Y%m%d)"
  printf 'USUARIO_DUENO=%s\n' "$dueno" >> "$conf"
fi

echo; echo "== Archivos =="
install -m 755 "$origen/recolector.py" "$origen/avisador.py" "$origen/bot.py" "$lib/"
for u in $nuevas homelab-avisos.service homelab-avisos-recolector.service; do
  install -m 644 "$origen/$u" /etc/systemd/system/
done
ls -l "$lib"
systemctl daemon-reload
systemctl start homelab-avisos-recolector.service

echo; echo "== Prueba de las órdenes (sin Telegram) =="
for orden in estado contenedores red; do
  echo "--- /$orden"
  runuser -u homelab-avisos -- "$lib/bot.py" --prueba "$orden"
done

echo
read -r -p "¿Se ve bien? Escribe si para activar el bot: " r
[ "$r" = si ] || { echo "No activado: los avisos siguen como estaban."; exit 0; }

echo; echo "== Activar =="
systemctl enable --now homelab-avisos-recolector.timer homelab-bot.service
sleep 5
systemctl --no-pager -n 0 status homelab-bot.service | sed -n '3p' || true
echo; echo "Exposición (cuanto más bajo, mejor):"
systemd-analyze security homelab-bot.service --no-pager | tail -1
echo
echo "HECHO: escribe /estado al bot en privado, o pulsa / para ver el menú."
