#!/bin/bash
# Homelab: revisa los discos de la base AISENS antes de formatearlos. SOLO LEE:
# no escribe en ningún disco. Como root:
#   bash revisar.sh               lo que hay conectado, la base y la salud SMART
#   bash revisar.sh prueba-corta  además, lanza la autoprueba corta de SMART (2 min;
#                                 la hace el propio disco y no toca los datos)
# Nunca muestra ni toca el disco del sistema ni el de datos (/srv/datos).
set -u
sistema=$(lsblk -no PKNAME "$(findmnt -no SOURCE /)")
datos=$(lsblk -no PKNAME "$(findmnt -no SOURCE /srv/datos)")
candidatos=()
for d in $(lsblk -dn -o NAME,TRAN | awk '$2 == "usb" {print $1}'); do
  [ "$d" = "$sistema" ] || [ "$d" = "$datos" ] || candidatos+=("$d")
done

echo "== Discos =="
echo "Sistema: $sistema | Datos (/srv/datos): $datos | Fuera de la revisión."
lsblk -d -o NAME,SIZE,TRAN,ROTA,MODEL,SERIAL
[ ${#candidatos[@]} -eq 0 ] && { echo "No hay discos USB nuevos. ¿Está la base encendida y conectada?"; exit 1; }
echo "Candidatos: ${candidatos[*]}"

echo; echo "== La base: chip USB y controlador (uas o usb-storage) =="
lsusb | grep -v -i -E 'root hub|hub$' || true
lsusb -t | grep -i -E 'Mass Storage|uas|usb-storage' || true

echo; echo "== Mensajes del núcleo de los últimos 30 min (cortes, reinicios, errores) =="
journalctl -k --since '-30min' --no-pager -q | grep -i -E 'uas|usb-storage|reset|I/O error|offline|sd[a-z]' | tail -30 || true

for d in "${candidatos[@]}"; do
  echo; echo "================ /dev/$d ================"
  for id in /dev/disk/by-id/*; do
    [ "$(readlink -f "$id")" = "/dev/$d" ] && echo "Nombre fijo: $id"
  done
  lsblk -o NAME,SIZE,FSTYPE,LABEL,MOUNTPOINTS "/dev/$d"
  echo "-- Firmas de sistemas de archivos (lo que se borrará):"
  wipefs -n "/dev/$d" "/dev/$d"?* 2>/dev/null || true
  findmnt -rn -S "/dev/$d"* >/dev/null 2>&1 && echo "ATENCIÓN: tiene algo montado."
  tipo=""
  for t in "" sat "usbjmicron" "usbasm1352r" "usbcypress" "usbprolific" "usbsunplus"; do
    if smartctl -i ${t:+-d $t} "/dev/$d" >/dev/null 2>&1; then tipo=$t; break; fi
  done
  echo "-- SMART (tipo ${tipo:-automático}):"
  smartctl -i -H ${tipo:+-d $tipo} "/dev/$d" | grep -E 'Model|Serial|Capacity|Rotation|Form Factor|overall-health|Power_On' || echo "No responde a SMART por esta base."
  smartctl -A ${tipo:+-d $tipo} "/dev/$d" 2>/dev/null | awk 'NR==1 || /^ *(1|5|9|10|12|187|188|194|196|197|198|199|200) /' || true
  smartctl -l error ${tipo:+-d $tipo} "/dev/$d" 2>/dev/null | grep -E 'No Errors|ATA Error Count' || true
  if [ "${1:-}" = prueba-corta ]; then
    smartctl -t short ${tipo:+-d $tipo} "/dev/$d" | grep -E 'Please wait|Testing has begun|aborted' || true
  else
    smartctl -l selftest ${tipo:+-d $tipo} "/dev/$d" 2>/dev/null | sed -n '/Num/,+3p' || true
  fi
done
echo
echo "Fíjate en: 5, 196, 197 y 198 a 0 (sectores malos o pendientes); 199 (errores del cable o la base)"
echo "sin subir entre revisiones; y que el núcleo no muestre reinicios del USB."
