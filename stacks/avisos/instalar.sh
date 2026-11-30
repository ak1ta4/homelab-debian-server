#!/bin/bash
# Homelab: instala los avisos del sistema por Telegram (Fase 5.2, parte D).
# - Se ejecuta desde el repositorio revisado: /opt/homelab/stacks/avisos.
# - Usuario homelab-avisos sin privilegios. El token y la ping URL se piden
#   sin mostrarlos y quedan en archivos de root 600 (LoadCredential).
# - Primero una pasada de prueba que solo imprime. Pide confirmación antes de
#   activar el temporizador y mandar el primer mensaje.
# - No toca Docker, SSH, Fail2ban ni la red.
# Ejecutar con: sudo bash /opt/homelab/stacks/avisos/instalar.sh
set -eu

origen=$(cd "$(dirname "$0")" && pwd)
lib=/usr/local/lib/homelab-avisos
etc=/etc/homelab/avisos
unidades="homelab-avisos-recolector.service homelab-avisos.service homelab-avisos-arranque.service homelab-avisos.timer"

for f in "$lib" "$etc" /etc/tmpfiles.d/homelab-avisos.conf; do
  [ -e "$f" ] && { echo "Ya existe $f: no toco nada."; exit 1; }
done
for u in $unidades; do
  [ -e "/etc/systemd/system/$u" ] && { echo "Ya existe $u: no toco nada."; exit 1; }
done
getent passwd homelab-avisos >/dev/null && { echo "Ya existe el usuario homelab-avisos: no toco nada."; exit 1; }

echo "== Datos =="
read -r -p "ID del grupo de Telegram (empieza por -): " chat
[[ "$chat" =~ ^-[0-9]+$ ]] || { echo "No parece un ID de grupo."; exit 1; }
ip_auto=$(ip -4 -o addr show eno1 | awk '{print $4}' | cut -d/ -f1)
read -r -p "IP del servidor en casa [$ip_auto]: " ip
ip=${ip:-$ip_auto}
[[ "$ip" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "IP no válida."; exit 1; }
read -r -s -p "Token del bot (no se ve): " token; echo
[[ "$token" == *:* ]] || { echo "No parece un token de BotFather."; exit 1; }
read -r -s -p "Ping URL del check 'avisos' de Healthchecks (no se ve): " hc; echo
[[ "$hc" =~ ^https://hc-ping\.com/[A-Za-z0-9/_-]+$ ]] || { echo "No parece una ping URL."; exit 1; }

echo; echo "== Usuario y archivos =="
adduser --system --group --no-create-home --home /nonexistent homelab-avisos
install -d -m 755 "$lib"
install -m 755 "$origen/recolector.py" "$origen/avisador.py" "$lib/"
install -d -m 750 -o root -g homelab-avisos "$etc"
( umask 077
  printf '%s\n' "$token" > "$etc/telegram_token"
  printf '%s\n' "$hc" > "$etc/hc_ping_url" )
unset token hc
printf 'CHAT_ID=%s\nIP_SERVIDOR=%s\nINTERFAZ=eno1\n' "$chat" "$ip" > "$etc/avisos.conf"
chown root:homelab-avisos "$etc/avisos.conf"
chmod 640 "$etc/avisos.conf"
install -m 644 "$origen/homelab-avisos.tmpfiles" /etc/tmpfiles.d/homelab-avisos.conf
for u in $unidades; do install -m 644 "$origen/$u" /etc/systemd/system/; done
ls -l "$lib" "$etc"
systemd-tmpfiles --create /etc/tmpfiles.d/homelab-avisos.conf
ls -ld /run/homelab-avisos
systemctl daemon-reload

echo; echo "== Recolector (root, sin red) =="
systemctl start homelab-avisos-recolector.service
systemctl --no-pager -n 0 status homelab-avisos-recolector.service | sed -n '3p' || true
ls -l /run/homelab-avisos/estado.json
cat /run/homelab-avisos/estado.json

echo; echo "== Prueba del avisador (solo imprime, no envía) =="
runuser -u homelab-avisos -- "$lib/avisador.py" --prueba

echo
read -r -p "¿Se ve bien? Escribe si para activarlo y mandar el primer mensaje: " r
[ "$r" = si ] || { echo "No activado. Para quitarlo: desinstalar.sh"; exit 0; }

echo; echo "== Activar =="
systemctl enable homelab-avisos-arranque.service
systemctl enable --now homelab-avisos.timer
systemctl start homelab-avisos.service
systemctl --no-pager -n 0 status homelab-avisos.service | sed -n '3p' || true
systemctl list-timers --no-pager homelab-avisos.timer | sed -n '1,2p'
echo; echo "Exposición (cuanto más bajo, mejor):"
systemd-analyze security homelab-avisos.service homelab-avisos-recolector.service --no-pager | tail -3
echo
echo "HECHO: en el grupo debe llegar 'Avisos del sistema activados'."
