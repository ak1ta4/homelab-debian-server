#!/bin/bash
# Homelab: instala o actualiza en el servidor el actualizador APT nocturno
# (homelab-apt-nightly.sh) y sus unidades de systemd, con la recuperacion de
# Dozzle tras actualizar Docker.
# - No toca paquetes, Docker ni contenedores: solo copia archivos, recarga
#   systemd y asegura que el temporizador esta activo. No lo ejecuta ahora.
# - Antes valida el script con bash -n y guarda copia con fecha de lo que ya
#   exista y cambie (.bak-AAAAMMDD-HHMMSS). Se puede repetir.
# Ejecutar con: sudo bash /opt/homelab/stacks/actualizador/instalar-apt-nightly.sh
set -eu

origen=$(cd "$(dirname "$0")" && pwd)
sello=$(date +%Y%m%d-%H%M%S)

[ "$(id -u)" -eq 0 ] || { echo "FALLA: ejecutalo con sudo"; exit 1; }
for f in homelab-apt-nightly.sh homelab-apt-nightly.service homelab-apt-nightly.timer; do
  [ -f "$origen/$f" ] || { echo "FALLA: falta $origen/$f"; exit 1; }
done
bash -n "$origen/homelab-apt-nightly.sh" || { echo "FALLA: el script no pasa bash -n"; exit 1; }

trap 'echo "FALLA: no se pudo completar la instalacion (linea $LINENO)"; exit 1' ERR

respaldar() {
  local destino=$1 fuente=$2
  if [ -e "$destino" ] && ! cmp -s "$fuente" "$destino"; then
    cp -a "$destino" "$destino.bak-$sello"
    echo "Copia: $destino.bak-$sello"
  fi
}

echo "== Instalar actualizador APT nocturno y unidades =="
respaldar /usr/local/sbin/homelab-apt-nightly.sh "$origen/homelab-apt-nightly.sh"
install -m 755 "$origen/homelab-apt-nightly.sh" /usr/local/sbin/homelab-apt-nightly.sh
for u in homelab-apt-nightly.service homelab-apt-nightly.timer; do
  respaldar "/etc/systemd/system/$u" "$origen/$u"
  install -m 644 "$origen/$u" "/etc/systemd/system/$u"
done
systemctl daemon-reload
systemctl enable --now homelab-apt-nightly.timer
echo
echo "Estado actual (sin cambiar nada mas):"
systemctl is-enabled homelab-apt-nightly.timer
systemctl list-timers --no-pager homelab-apt-nightly.timer | sed -n '1,3p'
echo
echo "HECHO: script y unidades instalados. Se aplicara en la proxima ejecucion de las 04:30."
