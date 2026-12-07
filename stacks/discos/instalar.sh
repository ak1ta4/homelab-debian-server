#!/bin/bash
# Homelab: salud de los discos con SMART (smartmontools de Debian).
# - Instala smartmontools sin recomendados (traerían correo) y desactiva smartd:
#   avisa por correo, que aquí no hay. Los avisos van por el bot.
# - Instala salud.py y su temporizador horario, y lo prueba.
# Ejecutar con: sudo bash /opt/homelab/stacks/discos/instalar.sh
set -eu

origen=$(cd "$(dirname "$0")" && pwd)
lib=/usr/local/lib/homelab-discos

echo "== 1. smartmontools =="
command -v /usr/sbin/smartctl >/dev/null || DEBIAN_FRONTEND=noninteractive \
  apt-get install -y --no-install-recommends smartmontools >/dev/null
/usr/sbin/smartctl --version | head -1
# El servicio real es smartmontools.service (smartd.service es un alias, y
# "disable --now" por el alias no lo para).
systemctl disable --now smartmontools.service 2>/dev/null || true
echo "smartd: $(systemctl is-enabled smartmontools.service 2>/dev/null), $(systemctl is-active smartmontools.service 2>/dev/null)"

echo; echo "== 2. Script y temporizador =="
install -d -m 755 "$lib"
install -m 755 "$origen/salud.py" "$lib/"
install -m 644 "$origen/homelab-discos.service" "$origen/homelab-discos.timer" /etc/systemd/system/
systemctl daemon-reload

echo; echo "== 3. Prueba =="
systemctl start homelab-discos.service
python3 -I -c "import json; d=json.load(open('/var/lib/homelab-discos/resultado.json')); \
[print(x['nombre'], x.get('modelo'), 'sano' if x.get('sano') else 'MAL', x.get('temperatura'), '°C,', \
x.get('desgaste'), '% gastado,', x.get('errores_medio'), 'errores') for x in d['discos']]; \
assert all(x['ok'] for x in d['discos']), 'algún disco no responde'; print('PRUEBA BIEN')"

echo; echo "== 4. Activar =="
systemctl enable --now homelab-discos.timer
echo "HECHO: salud de los discos cada hora."
