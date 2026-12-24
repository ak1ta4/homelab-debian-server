#!/bin/bash
# Homelab: pone al día en el servidor los scripts y las unidades de los avisos
# (D, E y F), del actualizador (G), de las copias (Fase 6), de AIDE (5.8) y de la
# salud de los discos, de las copias a la base AISENS y el horario de
# apt, desde el repositorio revisado. Para después de cada parche que los
# cambie. No crea usuarios ni toca secretos ni AdGuard.
# Ejecutar con: sudo bash /opt/homelab/stacks/avisos/actualizar.sh
set -eu

raiz=$(cd "$(dirname "$0")/.." && pwd)
av=$raiz/avisos
ac=$raiz/actualizador
[ -d /usr/local/lib/homelab-avisos ] && [ -d /usr/local/lib/homelab-actualizador ] || {
  echo "Falta algo por instalar: usa antes los instaladores."; exit 1; }

install -m 755 "$av"/recolector.py "$av"/avisador.py "$av"/bot.py "$av"/informe.py \
  /usr/local/lib/homelab-avisos/
install -m 755 "$ac/actualizador.py" /usr/local/lib/homelab-actualizador/
install -m 755 "$ac/homelab-apt-nightly.sh" /usr/local/sbin/
if [ -d /usr/local/lib/homelab-copias ]; then  # Fase 6
  install -m 755 "$raiz/copias/copias.py" /usr/local/lib/homelab-copias/
  install -m 644 "$raiz"/copias/homelab-copias.service "$raiz"/copias/homelab-copias.timer \
    /etc/systemd/system/
fi
if [ -d /usr/local/lib/homelab-suricata ]; then  # 5.9: Suricata
  install -m 755 "$raiz/suricata/resumen.py" "$raiz/suricata/reglas.sh" /usr/local/lib/homelab-suricata/
  install -m 644 "$raiz"/suricata/homelab-suricata-*.service "$raiz"/suricata/homelab-suricata-*.timer \
    /etc/systemd/system/
  install -m 644 "$raiz/suricata/logrotate" /etc/logrotate.d/homelab-suricata
  # Reglas propias y lista de desactivadas: se aplican con reglas.sh.
  # homelab.yaml (interfaces y salidas) pide reiniciar el contenedor.
  install -m 644 "$raiz/suricata/homelab.yaml" "$raiz/suricata/homelab.rules" /srv/suricata/homelab/
  install -m 644 "$raiz/suricata/disable.conf" /srv/suricata/etc/disable.conf
fi
if [ -d /usr/local/lib/homelab-snapshots ]; then  # snapshots
  install -m 755 "$raiz/snapshots/snapshots.py" /usr/local/lib/homelab-snapshots/
  install -m 644 "$raiz/snapshots/btrbk.conf" /etc/homelab/btrbk.conf
  install -m 644 "$raiz"/snapshots/homelab-snapshots.service "$raiz"/snapshots/homelab-snapshots.timer \
    /etc/systemd/system/
fi
if [ -d /usr/local/lib/homelab-wazuh ]; then  # 5.9.6: resumen de Wazuh
  install -m 755 "$raiz/wazuh/resumen.py" /usr/local/lib/homelab-wazuh/
  install -m 644 "$raiz"/wazuh/homelab-wazuh-resumen.service "$raiz"/wazuh/homelab-wazuh-resumen.timer \
    /etc/systemd/system/
fi
if [ -d /usr/local/lib/homelab-antivirus ]; then  # 5.7
  install -m 755 "$raiz/antivirus/antivirus.py" /usr/local/lib/homelab-antivirus/
  install -m 644 "$raiz/antivirus/logrotate" /etc/logrotate.d/homelab-antivirus
  install -m 644 "$raiz"/antivirus/homelab-antivirus.service "$raiz"/antivirus/homelab-antivirus.timer \
    /etc/systemd/system/
fi
if [ -d /usr/local/lib/homelab-discos ]; then  # salud de los discos
  install -m 755 "$raiz/discos/salud.py" /usr/local/lib/homelab-discos/
  install -m 644 "$raiz"/discos/homelab-discos.service "$raiz"/discos/homelab-discos.timer \
    /etc/systemd/system/
fi
if [ -d /usr/local/lib/homelab-externa ]; then  # 6.3: copias a la base AISENS
  install -m 755 "$raiz/discos-copia/externa.py" /usr/local/lib/homelab-externa/
  install -m 644 "$raiz/discos-copia/btrbk-replica.conf" /etc/homelab/btrbk-replica.conf
  install -m 644 "$raiz"/discos-copia/homelab-externa.* "$raiz"/discos-copia/homelab-scrub.* \
    /etc/systemd/system/
fi
if [ -d /usr/local/lib/homelab-aide ]; then  # 5.8
  install -m 755 "$raiz/aide/integridad.py" /usr/local/lib/homelab-aide/
  install -m 600 "$raiz/aide/aide.conf" /etc/homelab/aide/
  install -m 644 "$raiz"/aide/homelab-aide.service "$raiz"/aide/homelab-aide.timer \
    /etc/systemd/system/
fi
for u in "$av"/*.service "$av"/*.timer "$ac"/*.service "$ac"/*.timer; do
  install -m 644 "$u" /etc/systemd/system/
done
# El horario de apt, solo si cambia: con Persistent=true, mover la hora más
# tarde hace que apt se ponga al día en ese momento (y reinicie si hace falta).
apt_cambia=no
cmp -s "$ac/apt-daily-upgrade.timer.conf" /etc/systemd/system/apt-daily-upgrade.timer.d/homelab.conf || apt_cambia=si
install -d -m 755 /etc/systemd/system/apt-daily-upgrade.timer.d \
  /etc/systemd/system/apt-daily-upgrade.service.d
install -m 644 "$ac/apt-daily-upgrade.timer.conf" \
  /etc/systemd/system/apt-daily-upgrade.timer.d/homelab.conf
install -m 644 "$ac/apt-daily-upgrade.service.conf" \
  /etc/systemd/system/apt-daily-upgrade.service.d/homelab.conf
systemctl daemon-reload
systemctl restart homelab-actualizador.timer homelab-informe.timer
systemctl is-enabled --quiet homelab-copias.timer 2>/dev/null && systemctl restart homelab-copias.timer
if [ "$apt_cambia" = si ]; then
  echo "Cambia el horario de apt: puede actualizar ahora una vez y reiniciar si hace falta."
  systemctl restart apt-daily-upgrade.timer
fi
systemctl restart homelab-bot.service
echo "Próximas ejecuciones:"
systemctl list-timers --no-pager | grep -E 'copias|antivirus|actualizador|apt-nightly|apt-daily-upgrade|aide|discos|snapshots|suricata|wazuh|informe'
echo "HECHO: scripts y unidades al día."
