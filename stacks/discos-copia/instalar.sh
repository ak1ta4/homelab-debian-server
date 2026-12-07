#!/bin/bash
# Homelab: tareas de copia en los discos de la base AISENS (Fase 6.3), después
# de formatear.sh.
# - Instala rsync (Debian) si falta.
# - Crea en hdd-copias los repositorios de restic "datos" y "sistema", con los
#   parámetros de troceado de los originales, para que la copia deduplique igual.
# - Prepara la réplica en hdd-replica y su configuración de btrbk.
# - Instala externa.py, sus unidades y la prueba en seco.
# - Hace la primera pasada (la primera vez lo copia todo: tarda), restaura de
#   verdad y compara con el original, y activa los temporizadores.
# No borra nada. Se puede repetir.
# Ejecutar con: sudo bash /opt/homelab/stacks/discos-copia/instalar.sh
set -eu

origen=$(cd "$(dirname "$0")" && pwd)
lib=/usr/local/lib/homelab-externa
clave=/etc/homelab/copias/clave
prueba=/var/tmp/homelab-externa-prueba
export RESTIC_PASSWORD_FILE=$clave RESTIC_FROM_PASSWORD_FILE=$clave RESTIC_CACHE_DIR=/var/cache/homelab-externa

echo "== 1. Requisitos =="
command -v rsync >/dev/null || DEBIAN_FRONTEND=noninteractive \
  apt-get install -y --no-install-recommends rsync >/dev/null
rsync --version | head -1; restic version; btrbk --version
for p in /mnt/hdd-copias /mnt/hdd-replica; do
  [ "$(findmnt -no FSTYPE --mountpoint "$p")" = btrfs ] || { echo "NO: $p no está montado"; exit 1; }
done
[ -s "$clave" ] || { echo "NO: falta la clave de restic ($clave)"; exit 1; }

echo; echo "== 2. Repositorios de restic en hdd-copias =="
install -d -m 700 /mnt/hdd-copias/restic "$RESTIC_CACHE_DIR"
for par in datos:/var/backups/restic sistema:/srv/datos/copias/restic; do
  nombre=${par%%:*}; desde=${par#*:}; repo=/mnt/hdd-copias/restic/$nombre
  if [ -f "$repo/config" ]; then
    echo "$nombre: ya existe"
  else
    restic -r "$repo" init --from-repo "$desde" --copy-chunker-params 2>&1 | grep -v -i password
  fi
done

echo; echo "== 3. Réplica en hdd-replica =="
install -d -m 700 /mnt/hdd-replica/btrbk /mnt/hdd-replica/immich
install -d -m 755 /etc/homelab "$lib"
install -m 644 "$origen/btrbk-replica.conf" /etc/homelab/btrbk-replica.conf
btrbk -c /etc/homelab/btrbk-replica.conf -n resume --preserve-snapshots \
  | grep -E '^(\*\*\*|>>>|---|!!!)' | head -20 || true

echo; echo "== 4. Script y unidades =="
install -m 755 "$origen/externa.py" "$lib/"
install -m 644 "$origen"/homelab-externa.service "$origen"/homelab-externa.timer \
  "$origen"/homelab-scrub.service "$origen"/homelab-scrub.timer /etc/systemd/system/
systemctl daemon-reload

echo; echo "== 5. Primera pasada, con la unidad (la primera vez lo copia todo) =="
systemctl start homelab-externa.service || true
python3 -I -c "import json; d=json.load(open('/var/lib/homelab-externa/resultado.json')); \
[print('restic', r['nombre'], 'bien' if r['ok'] else 'FALLA', r.get('instantaneas'), 'instantáneas, última', \
r.get('ultima'), r.get('error', '')) for r in d['copias'].get('repos', [])]; \
print('réplica', 'bien' if d['replica']['ok'] else 'FALLA', d['replica'].get('subvolumenes'), \
d['replica'].get('immich'), d['replica'].get('errores'))"

echo; echo "== 6. Restaurar de verdad y comparar =="
rm -rf "$prueba"; install -d -m 700 "$prueba"
fallos=0
comparar() {  # original, copia
  if [ ! -f "$1" ] || [ ! -f "$2" ]; then echo "FALTA: $1 o $2"; fallos=$((fallos + 1))
  elif cmp -s "$1" "$2"; then echo "igual: $1"
  else echo "DISTINTO: $1"; fallos=$((fallos + 1)); fi
}
volcado=$(ls -1 /srv/datos/immich/backups/*.sql.gz | tail -1)
restic -r /mnt/hdd-copias/restic/datos restore latest --target "$prueba/d" --include "$volcado" >/dev/null
comparar "$volcado" "$prueba/d$volcado"
restic -r /mnt/hdd-copias/restic/sistema restore latest --target "$prueba/s" \
  --include /srv/adguard/conf/AdGuardHome.yaml >/dev/null
restic -r /srv/datos/copias/restic restore latest --target "$prueba/o" \
  --include /srv/adguard/conf/AdGuardHome.yaml >/dev/null
comparar "$prueba/o/srv/adguard/conf/AdGuardHome.yaml" "$prueba/s/srv/adguard/conf/AdGuardHome.yaml"
rm -rf "$prueba"
for r in datos sistema; do
  restic -r /mnt/hdd-copias/restic/$r check -q && echo "restic check $r: bien" || fallos=$((fallos + 1))
done
# Réplica: un archivo del último snapshot enviado, contra el mismo snapshot del origen.
ultimo=$(ls -1d /mnt/hdd-replica/btrbk/archivos.* | tail -1)
archivo=$(cd "$ultimo" && find . -type f -size +100k | head -1)
comparar "/srv/datos/snapshots/$(basename "$ultimo")/$archivo" "$ultimo/$archivo"
foto=$(cd /mnt/hdd-replica/immich/actual && find . -type f -size +100k | head -1)
comparar "/srv/datos/immich/$foto" "/mnt/hdd-replica/immich/actual/$foto"
btrfs subvolume show "$ultimo" | grep -E 'Received UUID|Flags'
[ "$fallos" -eq 0 ] || { echo "La prueba no coincide: no activo los temporizadores."; exit 1; }

echo; echo "== 7. Activar =="
systemctl enable --now homelab-externa.timer homelab-scrub.timer
systemctl list-timers --no-pager homelab-externa.timer homelab-scrub.timer | sed -n '1,3p'
df -h /mnt/hdd-copias /mnt/hdd-replica
echo "HECHO: copias a la base cada día a las 4:20 y scrub el primer domingo de cada mes."
