#!/bin/bash
# Homelab: informe diario por Telegram (Fase 5.2, parte F), sobre los avisos
# (D) y el bot (E) ya instalados.
# - Actualizaciones: añade trixie-updates y Claude Code a unattended-upgrades.
# - AdGuard: un usuario "informe" para leer las estadísticas. La contraseña se
#   genera aquí, va a un archivo de root 600 y no se muestra. AdGuard se para
#   unos segundos: mientras, la casa usa el DNS de respaldo.
# - Instala los scripts y las unidades nuevas, prueba el informe sin enviarlo
#   y pide confirmación antes de activarlo y mandar el primero.
# Ejecutar con: sudo bash /opt/homelab/stacks/avisos/instalar-informe.sh
set -eu

origen=$(cd "$(dirname "$0")" && pwd)
lib=/usr/local/lib/homelab-avisos
etc=/etc/homelab/avisos
ag=/srv/adguard/conf/AdGuardHome.yaml
apt=/etc/apt/apt.conf.d
nuevas="homelab-informe-recolector.service homelab-informe.service homelab-informe.timer"
fecha=$(date +%Y%m%d-%H%M)

[ -f /etc/systemd/system/homelab-bot.service ] || { echo "Primero instalar.sh e instalar-consultas.sh."; exit 1; }
for u in $nuevas; do
  [ -e "/etc/systemd/system/$u" ] && { echo "Ya existe $u: no toco nada."; exit 1; }
done
ip=$(sed -n 's/^IP_SERVIDOR=//p' "$etc/avisos.conf")

echo "== 1. Actualizaciones automáticas =="
[ -e "$apt/56homelab-unattended-upgrades-updates" ] || cat > "$apt/56homelab-unattended-upgrades-updates" <<'EOF'
// Homelab, Fase 5.2 F: también los arreglos urgentes de Debian entre versiones.
Unattended-Upgrade::Origins-Pattern {
        "origin=Debian,codename=${distro_codename}-updates";
};
EOF
[ -e "$apt/57homelab-unattended-upgrades-claude-code" ] || cat > "$apt/57homelab-unattended-upgrades-claude-code" <<'EOF'
// Homelab, Fase 5.2 F: Claude Code también se actualiza solo (lo pidió el dueño).
Unattended-Upgrade::Origins-Pattern {
        "origin=Anthropic,label=Anthropic,codename=stable";
};
EOF
ls -l "$apt"/5*homelab*
echo "Prueba en seco (no instala nada; tarda un poco):"
unattended-upgrade --dry-run -d 2>&1 | grep -E 'Allowed origins|Packages that will be upgraded' \
  | sed 's/, /\n  /g' || true

echo; echo "== 2. Usuario de AdGuard para las estadísticas =="
if [ -s "$etc/adguard" ]; then
  echo "Ya existe $etc/adguard: no toco AdGuard."
else
  python3 -c "import yaml,sys; d=yaml.safe_load(open('$ag')); \
assert all(u['name']!='informe' for u in d['users'])" || {
    echo "AdGuard ya tiene un usuario informe, o no leo su configuración."; exit 1; }
  read -r -p "Se para AdGuard unos segundos. Escribe si para seguir: " r
  [ "$r" = si ] || { echo "Parado aquí: no he tocado AdGuard ni lo demás."; exit 0; }
  clave=$(openssl rand -hex 24)
  hash=$(printf '%s' "$clave" | mkpasswd -m bcrypt -R 10 -s)
  docker compose -f /srv/adguard/compose.yaml stop
  # Pase lo que pase, AdGuard vuelve a arrancar (con la copia si falla).
  cp -a "$ag" "$ag.bak-$fecha"
  if ! python3 - "$ag" "$hash" <<'PY'
import sys, yaml
ruta, h = sys.argv[1], sys.argv[2]
lineas = open(ruta).read().split("\n")
i = lineas.index("users:")
lineas[i+1:i+1] = ["  - name: informe", "    password: " + h]
nuevo = "\n".join(lineas)
d = yaml.safe_load(nuevo)
nombres = [u["name"] for u in d["users"]]
assert "informe" in nombres and len(nombres) >= 2, nombres
open(ruta, "w").write(nuevo)
print("AdGuard: usuarios", nombres)
PY
  then
    echo "No pude añadir el usuario: dejo AdGuard como estaba."
    cp -a "$ag.bak-$fecha" "$ag"
    docker compose -f /srv/adguard/compose.yaml start
    exit 1
  fi
  docker compose -f /srv/adguard/compose.yaml start
  ( umask 077; printf 'informe:%s\n' "$clave" > "$etc/adguard" )
  unset clave hash
  sleep 5
  echo "AdGuard resuelve: $(dig +short +time=2 debian.org @127.0.0.1 | head -1)"
fi
ls -l "$etc/adguard"

echo; echo "== 3. Archivos =="
install -m 755 "$origen/recolector.py" "$origen/avisador.py" "$origen/bot.py" \
  "$origen/informe.py" "$lib/"
cp -a /etc/systemd/system/homelab-avisos.service "$etc/homelab-avisos.service.bak-$fecha"
for u in $nuevas homelab-avisos.service; do
  install -m 644 "$origen/$u" /etc/systemd/system/
done
ls -l "$lib"
systemctl daemon-reload

echo; echo "== 4. Registro del día (root, sin red) =="
systemctl start homelab-informe-recolector.service
systemctl --no-pager -n 0 status homelab-informe-recolector.service | sed -n '3p' || true
python3 -c "import json; d=json.load(open('/run/homelab-avisos/diario.json')); \
print({k: (len(v) if isinstance(v, (list, dict)) else v) for k, v in d.items()})"
echo "Final del arranque anterior (para saber si se apagó bien):"
journalctl -b -1 -n 3 -o cat --no-pager || true

echo; echo "== 5. Primera muestra =="
systemctl start homelab-avisos.service
ls -l /var/lib/homelab-avisos/

echo; echo "== 6. Prueba del informe (solo imprime, no envía) =="
systemd-run --quiet --wait --pipe --collect -p User=homelab-avisos -p Group=homelab-avisos \
  -p LoadCredential=adguard:"$etc/adguard" "$lib/informe.py" --prueba

echo
echo "El primer día faltan muestras y aún aprende qué equipos son los de casa."
read -r -p "¿Se ve bien? Escribe si para activarlo y mandar el primero: " r
[ "$r" = si ] || { echo "No activado. Para quitarlo: desinstalar.sh"; exit 0; }

echo; echo "== 7. Activar =="
systemctl enable --now homelab-informe.timer
systemctl restart homelab-bot.service
systemctl start homelab-informe.service
systemctl --no-pager -n 0 status homelab-informe.service | sed -n '3p' || true
systemctl list-timers --no-pager homelab-informe.timer | sed -n '1,2p'
echo; echo "Exposición (cuanto más bajo, mejor):"
systemd-analyze security homelab-informe.service homelab-informe-recolector.service \
  --no-pager | tail -3
echo
echo "HECHO: en el grupo debe llegar el informe, y /informe en el bot lo repite."
