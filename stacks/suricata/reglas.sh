#!/bin/bash
# Homelab: baja las reglas ET Open, aplica disable.conf y las recarga sin
# reiniciar Suricata. Lo ejecuta homelab-suricata-reglas.timer cada día.
set -eu
# Sin la prueba de suricata-update: cargaría las reglas otra vez dentro del
# mismo límite de memoria. Si la recarga falla, Suricata sigue con las de antes.
# La recarga la hace suricata-update (reload-command en /etc/suricata/update.yaml).
docker exec --user suricata suricata suricata-update --no-test -q
echo "Reglas: $(grep -c '^alert' /srv/suricata/lib/rules/suricata.rules) activas"
