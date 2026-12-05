#!/bin/bash
# Homelab: snapshots de btrfs del disco de datos con btrbk (de Debian).
# - Instala btrbk y desactiva su temporizador diario (no tiene configuración;
#   el nuestro es horario y con la nuestra).
# - Configuración en /etc/homelab/btrbk.conf; la carpeta de snapshots, solo root.
# - Prueba en seco, primer snapshot y temporizador.
# Ejecutar con: sudo bash /opt/homelab/stacks/snapshots/instalar.sh
set -eu

origen=$(cd "$(dirname "$0")" && pwd)
lib=/usr/local/lib/homelab-snapshots

echo "== 1. btrbk =="
command -v btrbk >/dev/null || DEBIAN_FRONTEND=noninteractive \
  apt-get install -y --no-install-recommends btrbk >/dev/null
btrbk --version
systemctl disable --now btrbk.timer 2>/dev/null || true
echo "btrbk.timer de Debian: $(systemctl is-enabled btrbk.timer 2>/dev/null)"

echo; echo "== 2. Configuración, script y unidades =="
findmnt /srv/datos >/dev/null || { echo "El disco de datos no está montado"; exit 1; }
btrfs subvolume show /srv/datos/snapshots >/dev/null
chmod 700 /srv/datos/snapshots
install -d -m 755 /etc/homelab "$lib"
install -m 644 "$origen/btrbk.conf" /etc/homelab/btrbk.conf
install -m 755 "$origen/snapshots.py" "$lib/"
install -m 644 "$origen/homelab-snapshots.service" "$origen/homelab-snapshots.timer" /etc/systemd/system/
systemctl daemon-reload

echo; echo "== 3. Prueba en seco =="
btrbk -c /etc/homelab/btrbk.conf dryrun | grep -E '^(Snapshot|Delete|\+\+\+|---)|snapshot' | head -20

echo; echo "== 4. Primer snapshot, con la unidad =="
systemctl start homelab-snapshots.service
btrbk -c /etc/homelab/btrbk.conf list snapshots
python3 -I -c "import json; d=json.load(open('/var/lib/homelab-snapshots/resultado.json')); \
print(d['subvolumenes']); assert d['ok'] and {'archivos','Videos'} <= set(d['subvolumenes']); print('PRUEBA BIEN')"

echo; echo "== 5. Activar =="
systemctl enable --now homelab-snapshots.timer
echo "HECHO: snapshots cada hora."
