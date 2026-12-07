#!/bin/bash
# Homelab: contenedores que se actualizan solos, con vuelta atrás (Fase 5.2, G).
# - Instala el actualizador y pone al día el avisador, el informe y el
#   recolector (leen su resultado y traen arreglos del informe). Requiere el
#   informe (F) instalado.
# - Primero una prueba que no cambia nada: qué haría y si las comprobaciones
#   de cada servicio pasan ahora.
# - Después, con confirmación, una vuelta atrás de verdad con Dozzle: lo
#   "actualiza" a su misma versión, simula que falla y vuelve atrás (unos 12
#   minutos; Dozzle se corta un momento). Y, con otra confirmación, activa el
#   temporizador de las 6:30. Las actualizaciones del sistema pasan a las
#   7:00-8:00 y esperan si el actualizador no ha terminado.
# Ejecutar con: sudo bash /opt/homelab/stacks/actualizador/instalar.sh
set -eu

origen=$(cd "$(dirname "$0")" && pwd)
lib=/usr/local/lib/homelab-actualizador
estado=/var/lib/homelab-actualizador

[ -e /etc/systemd/system/homelab-actualizador.service ] && {
  echo "Ya existe homelab-actualizador.service: no toco nada."; exit 1; }
[ -f /usr/local/lib/homelab-avisos/informe.py ] || {
  echo "Primero el informe: sudo bash /opt/homelab/stacks/avisos/instalar-informe.sh"; exit 1; }

echo "== Archivos =="
install -d -m 755 "$lib"
install -m 755 "$origen/actualizador.py" "$lib/"
install -m 755 "$origen/../avisos/avisador.py" "$origen/../avisos/informe.py" \
  "$origen/../avisos/recolector.py" /usr/local/lib/homelab-avisos/
install -m 644 "$origen/homelab-actualizador.service" "$origen/homelab-actualizador.timer" \
  /etc/systemd/system/
install -d -m 755 "$estado"
install -d -m 700 "$estado/docker"
systemctl daemon-reload
ls -l "$lib" /usr/local/lib/homelab-avisos/

export DOCKER_CONFIG="$estado/docker"
echo; echo "== Prueba (no cambia nada) =="
"$lib/actualizador.py" --prueba
echo "Cada servicio debe decir 'funciona'. Si alguno no, para aquí y pásaselo a Claude."

echo
read -r -p "¿Pruebo la vuelta atrás con Dozzle (unos 12 minutos)? Escribe si: " r
if [ "$r" = si ]; then
  actual=$(sed -n 's#^[[:space:]]*image: amir20/dozzle:\([^@[:space:]]*\).*#\1#p' /srv/dozzle/compose.yaml)
  echo "Dozzle está en $actual"
  "$lib/actualizador.py" --forzar dozzle "$actual" --simular-fallo || true
  echo; echo "Resultado (debe decir vuelta-atras):"
  cat "$estado/resultado.json"
  echo; echo "Dozzle ahora:"
  docker ps --filter name=dozzle --format '{{.Names}} {{.Status}} {{.Image}}'
  echo "En 5 minutos llega al grupo el aviso, marcado como prueba."
fi

echo
read -r -p "¿Activo las actualizaciones de cada mañana a las 6:30? Escribe si: " r
[ "$r" = si ] || { echo "No activado. Se puede lanzar a mano o activar después."; exit 0; }
install -d -m 755 /etc/systemd/system/apt-daily-upgrade.timer.d \
  /etc/systemd/system/apt-daily-upgrade.service.d
install -m 644 "$origen/apt-daily-upgrade.timer.conf" \
  /etc/systemd/system/apt-daily-upgrade.timer.d/homelab.conf
install -m 644 "$origen/apt-daily-upgrade.service.conf" \
  /etc/systemd/system/apt-daily-upgrade.service.d/homelab.conf
systemctl daemon-reload
# Con Persistent=true, mover la hora más tarde hace que apt se ponga al día
# ahora (y reinicie si hace falta).
echo "Cambia el horario de apt: puede actualizar ahora una vez y reiniciar si hace falta."
systemctl restart apt-daily-upgrade.timer
systemctl enable --now homelab-actualizador.timer
systemctl list-timers --no-pager homelab-actualizador.timer apt-daily-upgrade.timer
echo
echo "HECHO: cada día a las 6:30. El resultado sale en el informe de las 9:00."
