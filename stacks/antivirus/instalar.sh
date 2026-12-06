#!/bin/bash
# Homelab: antivirus con ClamAV (Fase 5.7).
# - Instala clamav y clamav-freshclam de Debian (sin el demonio clamd, que
#   ocuparía más de 1 GB de RAM todo el día). freshclam baja las firmas.
# - Prueba que detecta el archivo EICAR (inofensivo) con la misma unidad.
# - Hace el primer análisis completo y activa el temporizador de las 4:30.
# Ejecutar con: sudo bash /opt/homelab/stacks/antivirus/instalar.sh
set -eu

origen=$(cd "$(dirname "$0")" && pwd)
lib=/usr/local/lib/homelab-antivirus

echo "== 1. ClamAV =="
command -v clamscan >/dev/null || DEBIAN_FRONTEND=noninteractive \
  apt-get install -y --no-install-recommends clamav clamav-freshclam clamav-base >/dev/null
clamscan --version
echo "freshclam: $(systemctl is-active clamav-freshclam)"
# Debian 13 activa además clamav-freshclam-once.timer, una vez al día. Con el
# demonio en marcha choca con él («Failed to lock the log file») y se queda
# fallido, con su aviso en Telegram. Basta el demonio.
if systemctl is-enabled -q clamav-freshclam-once.timer 2>/dev/null; then
  systemctl disable --now -q clamav-freshclam-once.timer
fi
systemctl reset-failed clamav-freshclam-once.service 2>/dev/null || true
echo "freshclam-once.timer: $(systemctl is-enabled clamav-freshclam-once.timer 2>/dev/null || true) (debe salir disabled)"

echo; echo "== 2. Script y unidades =="
install -d -m 755 "$lib"
install -m 755 "$origen/antivirus.py" "$lib/"
install -m 644 "$origen/homelab-antivirus.service" "$origen/homelab-antivirus.timer" /etc/systemd/system/
install -m 644 "$origen/logrotate" /etc/logrotate.d/homelab-antivirus
systemctl daemon-reload

echo; echo "== 3. Prueba con EICAR, con la misma protección que la unidad =="
systemd-run --wait --pipe --quiet -p StateDirectory=homelab-antivirus \
  -p CapabilityBoundingSet=CAP_DAC_READ_SEARCH -p ProtectSystem=strict -p PrivateTmp=yes \
  -p PrivateNetwork=yes -p NoNewPrivileges=yes -p MemoryDenyWriteExecute=yes \
  "$lib/antivirus.py" --prueba

echo; echo "== 4. Primer análisis: completo, porque aún no hay resultado (unos 30 min) =="
systemctl start --no-block homelab-antivirus.service
echo "Sigue en segundo plano: journalctl -u homelab-antivirus -f"

echo; echo "== 5. Activar =="
systemctl enable homelab-antivirus.timer
systemctl start homelab-antivirus.timer
echo "HECHO: antivirus cada noche a las 4:30."
