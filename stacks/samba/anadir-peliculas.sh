#!/bin/bash
# Homelab: añadir el recurso compartido [peliculas] con escritura sobre la
# biblioteca /srv/datos/Videos/Películas, para poder arrastrar películas
# desde Windows sin más pasos.
#
# - Copia de seguridad de smb.conf antes de tocarlo.
# - Reutiliza el usuario Samba que ya usan [pc] y [subidas].
# - ACL de escritura (y ACL por defecto para carpetas nuevas) en la biblioteca.
# - create mask 0644 / directory mask 0755 para que Jellyfin pueda leer.
# - Valida con testparm y recarga smbd (sin cortar sesiones).
#
# Ejecutar como administrador:
#   sudo bash /opt/homelab/stacks/samba/anadir-peliculas.sh
set -eu

CONF=/etc/samba/smb.conf
BIBLIOTECA="/srv/datos/Videos/Películas"

echo "== Usuario Samba (el mismo de [pc] y [subidas]) =="
USUARIO_SAMBA=$(awk '/^\[pc\]/{f=1} f && /valid users/{print $NF; exit}' "$CONF")
[ -n "$USUARIO_SAMBA" ] || { echo "FALLA: no encuentro 'valid users' en [pc]"; exit 1; }
echo "Usuario: $USUARIO_SAMBA"

echo "== Copia de seguridad =="
sudo cp -a "$CONF" "$CONF.bak-$(date +%F-%H%M)"
echo "Copia en $CONF.bak-*"

echo "== Recurso [peliculas] =="
if grep -q '^\[peliculas\]' "$CONF"; then
  echo "Ya existe, no se duplica"
else
  cat <<EOF | sudo tee -a "$CONF" >/dev/null

[peliculas]
   comment = Biblioteca de peliculas (escritura)
   path = $BIBLIOTECA
   read only = no
   browseable = yes
   valid users = $USUARIO_SAMBA
   create mask = 0644
   directory mask = 0755
EOF
fi

echo "== ACL de escritura en la biblioteca =="
sudo setfacl -m "u:$USUARIO_SAMBA:rwx" "$BIBLIOTECA"
sudo setfacl -d -m "u:$USUARIO_SAMBA:rwx" "$BIBLIOTECA"
getfacl -p "$BIBLIOTECA" | grep "$USUARIO_SAMBA"

echo "== Validar y recargar =="
sudo testparm -s >/dev/null && echo "BIEN: testparm sin errores"
sudo systemctl reload smbd

echo
IP_LAN=$(ip -4 -o addr show scope global | awk '{print $4}' | cut -d/ -f1 | head -n1)
echo "HECHO. Desde Windows: \\\\${IP_LAN}\\peliculas"
echo "(o mapear unidad: net use P: \\\\${IP_LAN}\\peliculas /persistent:yes)"
