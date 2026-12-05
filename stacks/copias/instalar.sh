#!/bin/bash
# Homelab: copias de seguridad locales con restic (Fase 6.1).
# - Instala restic (Debian), genera la clave (root, 600; no se muestra) y crea
#   los dos repositorios: /var/backups/restic (nvme) y /srv/datos/copias/restic
#   (disco de datos, en un subvolumen propio).
# - Hace la primera copia, la comprueba leyendo todos los datos y restaura de
#   verdad unos archivos para compararlos con el original.
# - Activa el temporizador de las 3:00. No borra nada.
# Ejecutar con: sudo bash /opt/homelab/stacks/copias/instalar.sh
set -eu

origen=$(cd "$(dirname "$0")" && pwd)
lib=/usr/local/lib/homelab-copias
etc=/etc/homelab/copias
clave=$etc/clave
a=/var/backups/restic
b=/srv/datos/copias/restic
prueba=/var/tmp/homelab-copias-prueba
export RESTIC_PASSWORD_FILE=$clave RESTIC_CACHE_DIR=/var/cache/homelab-copias

echo "== 1. restic =="
command -v restic >/dev/null || DEBIAN_FRONTEND=noninteractive apt-get install -y restic >/dev/null
restic version

echo; echo "== 2. Clave y repositorios =="
install -d -m 700 "$etc" /var/cache/homelab-copias
if [ ! -s "$clave" ]; then
  ( umask 077; openssl rand -base64 48 | tr -d '\n' > "$clave" )
  echo "Clave nueva en $clave (no se muestra)."
fi
ls -l "$clave"
install -d -m 700 "$a"
if [ ! -e /srv/datos/copias ]; then
  btrfs subvolume create /srv/datos/copias
fi
chmod 700 /srv/datos/copias
install -d -m 700 "$b"
for r in "$a" "$b"; do
  [ -f "$r/config" ] || restic -r "$r" init 2>&1 | grep -v -i password
done

echo; echo "== 3. Archivos =="
install -d -m 755 "$lib"
install -m 755 "$origen/copias.py" "$lib/"
install -m 644 "$origen/homelab-copias.service" "$origen/homelab-copias.timer" /etc/systemd/system/
install -m 644 "$origen/../actualizador/homelab-actualizador.service" /etc/systemd/system/
install -m 644 "$origen/../actualizador/apt-daily-upgrade.service.conf" \
  /etc/systemd/system/apt-daily-upgrade.service.d/homelab.conf
systemctl daemon-reload

echo; echo "== 4. Primera copia (la primera vez tarda: lo copia todo) =="
systemctl start homelab-copias.service || true
journalctl -u homelab-copias.service -n 5 -o cat --no-pager

echo; echo "== 5. Comprobación leyendo todos los datos =="
CACHE_DIRECTORY=/var/cache/homelab-copias "$lib/copias.py" --comprobar-todo

echo; echo "== 6. Restaurar de verdad y comparar =="
rm -rf "$prueba"; install -d -m 700 "$prueba"
# Una foto: subida a Immich o, si aún no hay, de la biblioteca del PC.
foto=$(find /srv/datos/immich/upload /srv/datos/immich/library /srv/datos/archivos/pc/imagenes \
  -type f -size +100k -not -path '*/.immich*' 2>/dev/null | head -1)
volcado=$(ls -1 /srv/datos/immich/backups/*.sql.gz | tail -1)
fallos=0
comparar() {  # repositorio, archivo original, archivo restaurado
  if [ ! -f "$2" ] || [ ! -f "$3" ]; then echo "FALTA: ${2:-sin archivo}"; fallos=$((fallos + 1))
  elif [ "$(sha256sum < "$2")" = "$(sha256sum < "$3")" ]; then echo "igual: $2"
  else echo "DISTINTO: $2"; fallos=$((fallos + 1)); fi
}
restic -r "$a" restore latest --target "$prueba/a" --include "$foto" --include "$volcado" >/dev/null
comparar "$a" "$foto" "$prueba/a$foto"
comparar "$a" "$volcado" "$prueba/a$volcado"
gunzip -t "$prueba/a$volcado" && echo "el volcado de Immich restaurado se lee entero"
restic -r "$b" restore latest --target "$prueba/b" --include /srv/adguard/conf/AdGuardHome.yaml \
  --include /var/lib/homelab-copias/sqlite/srv/beszel/datos/data.db >/dev/null
comparar "$b" /srv/adguard/conf/AdGuardHome.yaml "$prueba/b/srv/adguard/conf/AdGuardHome.yaml"
python3 -I -c "import sqlite3,sys; print('SQLite de Beszel restaurada:', \
sqlite3.connect(sys.argv[1]).execute('pragma integrity_check').fetchone()[0])" \
  "$prueba/b/var/lib/homelab-copias/sqlite/srv/beszel/datos/data.db"
rm -rf "$prueba"
[ "$fallos" -eq 0 ] || { echo "La restauración no coincide: no activo el temporizador."; exit 1; }

echo; echo "== 7. Activar =="
systemctl enable --now homelab-copias.timer
systemctl list-timers --no-pager homelab-copias.timer | sed -n '1,2p'
du -sh "$a" "$b"
echo "HECHO: copias cada día a las 3:00. Guarda la clave en Bitwarden al volver."
