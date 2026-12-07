#!/bin/bash
# Homelab: integridad de archivos con AIDE (Fase 5.8).
# - Instala AIDE de Debian (sin aide-common: la configuración es la nuestra).
# - Crea la base de referencia y la comprueba con dos cambios a propósito: uno
#   normal (importante) y uno en /root/.ssh (crítico). Los deshace después.
# - Activa el temporizador de las 8:30.
# Ejecutar con: sudo bash /opt/homelab/stacks/aide/instalar.sh
set -eu

origen=$(cd "$(dirname "$0")" && pwd)
lib=/usr/local/lib/homelab-aide

echo "== 1. AIDE =="
command -v aide >/dev/null || DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends aide >/dev/null
aide --version 2>&1 | head -1

echo; echo "== 2. Archivos =="
install -d -m 700 /etc/homelab/aide
install -m 600 "$origen/aide.conf" /etc/homelab/aide/
install -d -m 755 "$lib"
install -m 755 "$origen/integridad.py" "$lib/"
install -m 644 "$origen/homelab-aide.service" "$origen/homelab-aide.timer" /etc/systemd/system/
systemctl daemon-reload
aide --config /etc/homelab/aide/aide.conf --config-check && echo "configuración bien"

echo; echo "== 3. Base de referencia (la primera vez tarda unos minutos) =="
systemctl start homelab-aide.service
cat /var/lib/homelab-aide/resultado.json; echo

echo; echo "== 4. Prueba: un cambio normal y uno crítico =="
install -d -m 700 /root/.ssh
echo "prueba" > /etc/homelab/aide/prueba-aide
echo "prueba" > /root/.ssh/prueba-aide
systemctl start homelab-aide.service
python3 -I -c "import json; c=json.load(open('/var/lib/homelab-aide/resultado.json'))['cambios']; \
print('críticos:', c['criticos']); print('otros:', c['otros']); \
assert any('/root/.ssh/prueba-aide' in r for r in c['criticos']), 'falta el crítico'; \
assert any('/etc/homelab/aide/prueba-aide' in r for r in c['otros']), 'falta el normal'; \
print('PRUEBA BIEN')"
rm -f /etc/homelab/aide/prueba-aide /root/.ssh/prueba-aide
systemctl start homelab-aide.service  # anota el borrado de la prueba
systemctl start homelab-aide.service  # y deja el resultado limpio, sin aviso falso
python3 -I -c "import json; d=json.load(open('/var/lib/homelab-aide/resultado.json')); \
print('después de deshacer: críticos', d['cambios']['criticos'], '· duración', d['duracion'], 's')"

echo; echo "== 5. Activar =="
systemctl enable --now homelab-aide.timer
systemctl list-timers --no-pager homelab-aide.timer | sed -n '1,2p'
echo "HECHO: integridad cada día a las 8:30, en el informe de las 9:00."
