#!/usr/bin/env bash
# Homelab: conecta los triggers webhook de Nuphos con generar-snapshot.py.
# OBSOLETO: Nuphos suspendido el 2026-12-17; generar-snapshot.py ya solo avisa
# por Telegram/Discord local y no lee /etc/homelab/nuphos-webhooks.env.
#
# Requiere haber creado antes en Nuphos (desde el chat privado de cada bot):
#   - Aegis:    trigger webhook "Alerta seguridad homelab"
#   - Pulse:    trigger webhook "Alerta rendimiento homelab"
# y opcionalmente pasar otros nombres: sudo bash configurar-webhooks.sh "Nombre Aegis" "Nombre Pulse"
#
# Escribe /etc/homelab/nuphos-webhooks.env (root:root, 600) con las URLs locales
# http://127.0.0.1:3100/webhooks/<id> y sus secretos (X-Webhook-Secret).
# No imprime ningún secreto en pantalla. No toca los triggers ni reinicia nada.
set -euo pipefail

if [[ "$(id -u)" -ne 0 ]]; then
  echo "Ejecuta este script con sudo: sudo bash $0" >&2
  exit 1
fi

NOMBRE_AEGIS="${1:-Alerta seguridad homelab}"
NOMBRE_PULSE="${2:-Alerta rendimiento homelab}"
TMP="$(mktemp)"
trap 'rm -f "$TMP"' EXIT
chmod 600 "$TMP"

docker exec nuphos-mongo mongosh --quiet \
  "mongodb://127.0.0.1:27017/nuphos?directConnection=true" --eval '
const out = [];
db.agent_triggers.find({ triggerType: "webhook" }).forEach((t) => {
  out.push({
    name: t.name,
    id: t._id.toString(),
    secret: t.webhookSecret || "",
    enabled: t.enabled !== false,
  });
});
print(JSON.stringify(out));
' > "$TMP"

python3 - "$TMP" "$NOMBRE_AEGIS" "$NOMBRE_PULSE" <<'PY'
import json
import os
import pathlib
import sys

ruta_tmp, nombre_aegis, nombre_pulse = sys.argv[1:4]
try:
    lista = json.loads(pathlib.Path(ruta_tmp).read_text(encoding="utf-8").strip() or "[]")
except ValueError as exc:
    print(f"FALLA: respuesta de Mongo no es JSON valido ({exc})")
    sys.exit(1)
datos = {item.get("name"): item for item in lista if isinstance(item, dict)}

faltan = []
for nombre in (nombre_aegis, nombre_pulse):
    item = datos.get(nombre) or {}
    if not item.get("id") or not item.get("secret"):
        faltan.append(nombre)
if faltan:
    print("FALLA: faltan triggers webhook en Nuphos (o no tienen secreto):")
    for nombre in faltan:
        print(f"  - {nombre}")
    print("Crealos primero desde el chat privado de Aegis/Pulse y repite este script.")
    sys.exit(1)

lineas = [
    "# Homelab: webhooks locales de Nuphos leidos por homelab-estado-snapshot",
    f"WEBHOOK_AEGIS_URL=http://127.0.0.1:3100/webhooks/{datos[nombre_aegis]['id']}",
    f"WEBHOOK_AEGIS_SECRET={datos[nombre_aegis]['secret']}",
    f"WEBHOOK_PULSE_URL=http://127.0.0.1:3100/webhooks/{datos[nombre_pulse]['id']}",
    f"WEBHOOK_PULSE_SECRET={datos[nombre_pulse]['secret']}",
]
destino = pathlib.Path("/etc/homelab/nuphos-webhooks.env")
destino.parent.mkdir(parents=True, exist_ok=True)
tmp_destino = destino.with_suffix(".env.tmp")
tmp_destino.write_text("\n".join(lineas) + "\n", encoding="utf-8")
os.chmod(tmp_destino, 0o600)
os.replace(tmp_destino, destino)

print("HECHO: /etc/homelab/nuphos-webhooks.env actualizado (600, sin mostrar secretos)")
for nombre, clave in ((nombre_aegis, "Aegis"), (nombre_pulse, "Pulse")):
    item = datos[nombre]
    estado = "habilitado" if item.get("enabled") else "DESHABILITADO"
    print(f"  {clave}: trigger {item['id']} ({estado})")
PY
