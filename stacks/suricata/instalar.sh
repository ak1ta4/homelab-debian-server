#!/bin/bash
# Homelab: Suricata en modo IDS (solo mira, no bloquea). Fase 5.9, paso 1.
# - Usuario homelab-suricata (dueño de sus archivos; la imagen lo usa con
#   PUID/PGID) y carpetas en /srv/suricata.
# - Reglas ET Open con suricata-update, sin las de disable.conf, más las propias
#   de homelab.rules. Prueba de la configuración antes de arrancar.
# - Arranca el contenedor y hace la prueba de verdad: una petición HTTP real que
#   dispara la regla de prueba 9000001.
# - Temporizadores: reglas cada día y resumen cada 5 minutos; rotación de registros.
# Se puede repetir: no borra nada.
# Ejecutar con: sudo bash /opt/homelab/stacks/suricata/instalar.sh
set -eu

origen=$(cd "$(dirname "$0")" && pwd)
dir=/srv/suricata
lib=/usr/local/lib/homelab-suricata
compose="docker compose -f $dir/compose.yaml"
opciones='--include /etc/suricata-homelab/homelab.yaml --set detect.profile=low'

echo "== 1. Usuario y carpetas =="
getent passwd homelab-suricata >/dev/null || \
  useradd --system --no-create-home --shell /usr/sbin/nologin homelab-suricata
install -d -m 755 "$dir" "$dir/homelab"
install -d -m 750 "$dir/etc" "$dir/lib" "$dir/log"
install -m 644 "$origen/compose.yaml" "$dir/compose.yaml"
install -m 644 "$origen/homelab.yaml" "$origen/homelab.rules" "$dir/homelab/"
install -m 644 "$origen/disable.conf" "$dir/etc/disable.conf"
printf 'SURICATA_UID=%s\nSURICATA_GID=%s\n' "$(id -u homelab-suricata)" "$(id -g homelab-suricata)" \
  > "$dir/.env"
chmod 600 "$dir/.env"
echo "homelab-suricata: $(id homelab-suricata)"

echo; echo "== 2. Imagen, configuración por defecto y reglas ET Open =="
$compose pull -q
$compose run --rm --no-deps --entrypoint /bin/sh suricata -c \
  "cp -an /etc/suricata.dist/* /etc/suricata/ && suricata-update -q --no-test 2>&1 | grep -v 'Reload command' || true"
# Lo de arriba corre como root: todo vuelve a su usuario, para que la
# actualización diaria (como suricata) pueda escribir.
chown -R homelab-suricata:homelab-suricata "$dir/etc" "$dir/lib" "$dir/log"
echo "Reglas ET Open activas: $(grep -c '^alert' $dir/lib/rules/suricata.rules)"

echo; echo "== 3. Prueba de la configuración =="
$compose run --rm --no-deps --entrypoint /bin/sh suricata -c "suricata -T $opciones" 2>&1 | tail -2

echo; echo "== 4. Arrancar =="
$compose up -d 2>&1 | tail -1
for _ in $(seq 60); do
  grep -q 'Engine started' "$dir/log/suricata.log" 2>/dev/null && break
  sleep 3
done
grep -E 'rules successfully loaded|Engine started' "$dir/log/suricata.log" | tail -2 | cut -c1-150
docker exec --user suricata suricata suricatasc -c uptime

echo; echo "== 5. Prueba de verdad: la regla 9000001 con una petición real =="
curl -s -o /dev/null --max-time 15 http://example.com/homelab-prueba-suricata || true
sleep 8
if grep -q '"signature_id":9000001' "$dir/log/eve.json"; then
  echo "PRUEBA BIEN: Suricata ve el tráfico de eno1 y da la alerta"
else
  echo "LA PRUEBA FALLA: no hay alerta 9000001 en eve.json"; exit 1
fi

echo; echo "== 6. Scripts, temporizadores y rotación =="
install -d -m 755 "$lib"
install -m 755 "$origen/resumen.py" "$origen/reglas.sh" "$lib/"
install -m 644 "$origen"/homelab-suricata-*.service "$origen"/homelab-suricata-*.timer /etc/systemd/system/
install -m 644 "$origen/logrotate" /etc/logrotate.d/homelab-suricata
logrotate -d /etc/logrotate.d/homelab-suricata 2>&1 | grep -q 'error' && { echo "logrotate: error"; exit 1; }
systemctl daemon-reload
systemctl start homelab-suricata-resumen.service
systemctl enable --now homelab-suricata-reglas.timer homelab-suricata-resumen.timer
echo "HECHO: Suricata en marcha; reglas a las 5:45, resumen cada 5 minutos."
