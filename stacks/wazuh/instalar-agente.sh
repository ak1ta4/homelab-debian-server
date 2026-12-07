#!/bin/bash
# Homelab: agente de Wazuh en el servidor (Fase 5.9, paso 3).
# - Repositorio oficial de Wazuh (clave 0DCF CA55 47B1 9D2A 6099 5060 96B3 EE5F
#   2911 1145), la MISMA versión que el manager, retenida, y el repositorio
#   desactivado después (lo recomienda Wazuh: nada de subidas por accidente).
# - Respuesta activa desactivada también en el agente.
# - Lee además el eve.json de Suricata y los eventos del antivirus (agente.conf).
#   El journal y dpkg ya los lee su configuración por defecto.
# - Pruebas reales: el agente aparece activo; un intento de SSH falso (escrito
#   en el journal con logger, sin tocar SSH), la regla 9000001 de Suricata y un
#   archivo nuevo en /etc llegan al indexer como alertas. Si está el antivirus,
#   también su prueba con EICAR (regla propia 100202, nivel 12).
# Ejecutar con: sudo bash /opt/homelab/stacks/wazuh/instalar-agente.sh
set -eu

origen=$(cd "$(dirname "$0")" && pwd)
version=4.14.11-1
conf=/var/ossec/etc/ossec.conf
huella=0DCFCA5547B19D2A6099506096B3EE5F29111145

echo "== 1. Repositorio y agente $version =="
if ! dpkg -s wazuh-agent >/dev/null 2>&1; then
  tmp=$(mktemp -d)
  curl -fsS --max-time 30 https://packages.wazuh.com/key/GPG-KEY-WAZUH -o "$tmp/clave"
  gpg --show-keys --with-colons "$tmp/clave" | grep -q "^fpr:::::::::$huella:" || \
    { echo "La clave de Wazuh no es la esperada"; exit 1; }
  gpg --dearmor < "$tmp/clave" > /usr/share/keyrings/wazuh.gpg
  chmod 644 /usr/share/keyrings/wazuh.gpg
  rm -r "$tmp"
  echo "deb [signed-by=/usr/share/keyrings/wazuh.gpg] https://packages.wazuh.com/4.x/apt/ stable main" \
    > /etc/apt/sources.list.d/wazuh.list
  apt-get update -qq
  DEBIAN_FRONTEND=noninteractive WAZUH_MANAGER=127.0.0.1 WAZUH_AGENT_NAME=servidor \
    apt-get install -y -qq "wazuh-agent=$version" >/dev/null
fi
apt-mark hold wazuh-agent >/dev/null
sed -i 's/^deb /#deb /' /etc/apt/sources.list.d/wazuh.list
dpkg -s wazuh-agent | grep -E '^(Version|Status)'

echo; echo "== 2. Configuración =="
cp -n "$conf" "$conf.original"
ORIGEN="$origen" CONF="$conf" python3 -I - <<'PY'
import os, re
conf, origen = os.environ["CONF"], os.environ["ORIGEN"]
t = open(conf).read()
# Respuesta activa: desactivada (el bloque del agente trae <disabled>no</disabled>).
t, n = re.subn(r"(<active-response>\s*<disabled>)no(</disabled>)", r"\1yes\2", t)
# El bloque propio: se quita el anterior y se pone el del repositorio al final.
t = re.sub(r"\n?<ossec_config>\s*<!-- homelab:.*?</ossec_config>\n?", "\n", t, flags=re.S)
t = t.rstrip("\n") + "\n\n" + open(f"{origen}/agente.conf").read()
open(conf + ".tmp", "w").write(t)
os.chmod(conf + ".tmp", 0o640)
os.replace(conf + ".tmp", conf)
print(f"respuesta activa desactivada ({n} cambio{'s' if n != 1 else ''}), bloque propio puesto")
PY
chown root:wazuh "$conf"
# El archivo del antivirus existe desde el principio (sin vaciarlo si ya está).
av=/var/lib/homelab-antivirus/detecciones.json
[ ! -d /var/lib/homelab-antivirus ] || [ -e "$av" ] || install -m 640 /dev/null "$av"
grep -A1 '<active-response>' "$conf" | grep -q '<disabled>yes</disabled>' || { echo "MAL: respuesta activa"; exit 1; }

echo; echo "== 3. Arrancar =="
systemctl enable -q wazuh-agent
inicio=$(date '+%Y/%m/%d %H:%M:%S')
systemctl restart wazuh-agent
for _ in $(seq 30); do
  docker exec wazuh-manager /var/ossec/bin/agent_control -l 2>/dev/null | grep -q 'servidor.*Active' && break
  sleep 3
done
docker exec wazuh-manager /var/ossec/bin/agent_control -l | grep -E 'ID:' | sed 's/IP: [^,]*,/IP: (local),/'
id=$(docker exec wazuh-manager /var/ossec/bin/agent_control -l | sed -n 's/.*ID: \([0-9]*\), Name: servidor,.*/\1/p')
[ -n "$id" ] || { echo "MAL: el agente no aparece"; exit 1; }

# Al conectarse por primera vez, el agente recibe la configuración compartida
# del manager y se reinicia solo (unos segundos sin leer), y su primer escaneo
# de integridad toma como base lo que haya. Las pruebas, después de ese escaneo.
echo "Esperando a que el agente termine su primer escaneo..."
for _ in $(seq 60); do
  awk -v d="$inicio" '($1" "$2) >= d' /var/ossec/logs/ossec.log | \
    grep -q 'File integrity monitoring scan ended' && break
  sleep 5
done
sleep 15

echo; echo "== 4. Pruebas reales =="
marca="homelab-prueba-wazuh-$(date +%s)"
logger -t sshd "Failed password for invalid user $marca from 192.0.2.10 port 4444 ssh2"
curl -s -o /dev/null --max-time 15 http://example.com/homelab-prueba-suricata || true
touch "/etc/homelab/$marca"
docker exec wazuh-manager /var/ossec/bin/agent_control -r -u "$id" >/dev/null  # escaneo FIM ya
busca() {  # $1 consulta (query_string): ¿cuántas alertas en los últimos 15 min?
  pw=$(grep '^WAZUH_INDEXER_PASSWORD=' /srv/wazuh/.env | cut -d= -f2-)
  printf 'user = "admin:%s"\n' "$pw" | docker exec -i wazuh-indexer curl -sk -K - \
    -H 'Content-Type: application/json' "https://localhost:9200/wazuh-alerts-*/_count" \
    -d "{\"query\":{\"bool\":{\"must\":[{\"query_string\":{\"query\":\"$1\"}},{\"range\":{\"timestamp\":{\"gte\":\"now-15m\"}}}]}}}" | \
    python3 -I -c 'import json,sys; print(json.load(sys.stdin).get("count", 0))'
}
pruebas=("SSH falso|data.srcuser:\\\"$marca\\\" OR full_log:*$marca*"
         "Suricata 9000001|data.alert.signature_id:9000001"
         "FIM, archivo nuevo en /etc/homelab|syscheck.path:\\\"/etc/homelab/$marca\\\"")
if [ -x /usr/local/lib/homelab-antivirus/antivirus.py ]; then
  /usr/local/lib/homelab-antivirus/antivirus.py --prueba >/dev/null
  pruebas+=("Antivirus, EICAR (regla 100202)|rule.id:100202 AND data.modo:prueba")
fi
fallos=0
for prueba in "${pruebas[@]}"; do
  nombre=${prueba%%|*}; consulta=${prueba#*|}
  n=0
  for _ in $(seq 40); do n=$(busca "$consulta"); [ "$n" -gt 0 ] && break; sleep 6; done
  if [ "$n" -gt 0 ]; then echo "BIEN: $nombre ($n alerta)"; else echo "MAL: $nombre"; fallos=1; fi
done
rm -f "/etc/homelab/$marca"
[ "$fallos" = 0 ] || { echo "ALGUNA PRUEBA FALLA"; exit 1; }
echo "HECHO: agente $version conectado, con Suricata, antivirus, journal y FIM."
