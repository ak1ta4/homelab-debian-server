#!/bin/bash
# Homelab: formatea los dos discos de la base AISENS, cada uno por separado (sin
# RAID), y los monta en /mnt. BORRA TODO LO QUE TENGAN. Como root, con el sí del
# dueño y con los números de serie que dio revisar.sh:
#   CONFIRMO="<serie del 1> <serie del 2>" bash formatear.sh /dev/disk/by-id/<1> /dev/disk/by-id/<2>
# El 1 será "hdd-copias" (/mnt/hdd-copias: copia de los repositorios de restic) y
# el 2 "hdd-replica" (/mnt/hdd-replica: réplica de /srv/datos).
# Van en /mnt y no en /srv: la copia nocturna guarda todo /srv.
# Se niega si el disco es el del sistema o el de datos, no es USB, tiene algo
# montado o en uso, o la serie no coincide.
set -eu
[ $# -eq 2 ] || { echo "Uso: CONFIRMO=\"serie1 serie2\" bash $0 /dev/disk/by-id/<1> /dev/disk/by-id/<2>"; exit 1; }
read -r -a series <<<"${CONFIRMO:-}"
nombres=(hdd-copias hdd-replica)
sistema=$(lsblk -no PKNAME "$(findmnt -no SOURCE /)")
datos=$(lsblk -no PKNAME "$(findmnt -no SOURCE /srv/datos)")
fstab=/etc/fstab

echo "== Comprobaciones antes de tocar nada =="
devs=()
for i in 0 1; do
  id=${*:i+1:1}
  case "$id" in /dev/disk/by-id/*) ;; *) echo "Usa el nombre fijo de /dev/disk/by-id/: $id"; exit 1 ;; esac
  dev=$(readlink -f "$id"); d=${dev#/dev/}
  [ -b "$dev" ] || { echo "No existe: $id"; exit 1; }
  [ "$(lsblk -dno TYPE "$dev")" = disk ] || { echo "No es un disco entero: $id"; exit 1; }
  [ "$d" != "$sistema" ] && [ "$d" != "$datos" ] || { echo "NO: $dev es el disco del sistema o el de datos."; exit 1; }
  [ "$(lsblk -dno TRAN "$dev")" = usb ] || { echo "NO: $dev no está conectado por USB."; exit 1; }
  if lsblk -nro MOUNTPOINTS "$dev" | grep -q .; then echo "NO: $dev tiene algo montado."; exit 1; fi
  if [ -n "$(ls -A "/sys/block/$d/holders" 2>/dev/null)" ]; then echo "NO: $dev lo usa RAID o LVM."; exit 1; fi
  grep -q "^$dev" /proc/swaps && { echo "NO: $dev tiene swap."; exit 1; }
  serie=$(lsblk -dno SERIAL "$dev" | tr -d ' ')
  [ -n "${series[$i]:-}" ] && [ "${series[$i]}" = "$serie" ] \
    || { echo "NO: la serie de $dev es '$serie' y en CONFIRMO pone '${series[$i]:-nada}'."; exit 1; }
  devs+=("$dev")
  echo "$((i + 1)). $dev ($id) -> ${nombres[$i]}: $(lsblk -dno SIZE,MODEL "$dev"), serie $serie"
done
[ "${devs[0]}" != "${devs[1]}" ] || { echo "NO: es el mismo disco dos veces."; exit 1; }

echo; echo "== Copia de $fstab =="
cp -a "$fstab" "$fstab.antes-hdd-$(date +%Y%m%d-%H%M%S)"

for i in 0 1; do
  dev=${devs[$i]}; nombre=${nombres[$i]}; punto=/mnt/$nombre
  echo; echo "== $nombre en $dev =="
  wipefs -a -q "$dev"?* 2>/dev/null || true
  wipefs -a -q "$dev"
  printf 'label: gpt\n,,L\n' | sfdisk -q --wipe always --wipe-partitions always "$dev"
  sfdisk -q --part-label "$dev" 1 "$nombre"
  partprobe "$dev"; udevadm settle
  part=$(lsblk -lnpo NAME,TYPE "$dev" | awk '$2 == "part" {print $1; exit}')
  mkfs.btrfs -q -f -L "$nombre" "$part"
  udevadm settle
  uuid=$(blkid -s UUID -o value "$part")
  install -d -m 700 "$punto"
  sed -i "\|[[:space:]]$punto[[:space:]]|d" "$fstab"
  printf 'UUID=%s %s btrfs noatime,nofail,x-systemd.device-timeout=15s 0 0  # Homelab: %s (base AISENS)\n' \
    "$uuid" "$punto" "$nombre" >> "$fstab"
done

echo; echo "== Montar y comprobar =="
findmnt --verify --tab-file "$fstab" 2>&1 | tail -3
systemctl daemon-reload
for nombre in "${nombres[@]}"; do
  mount "/mnt/$nombre"
  chmod 700 "/mnt/$nombre"
  findmnt -no SOURCE,FSTYPE,OPTIONS "/mnt/$nombre"
  btrfs filesystem usage -b "/mnt/$nombre" | awk '/Device size|Free \(estimated\)/'
done
echo; echo "HECHO. Lo siguiente: las tareas de copia (restic copy y la réplica), el scrub mensual y su salud en los avisos."
