#!/bin/bash
# Homelab: cambia la contraseña de admin de Wazuh (el usuario del panel y del indexer).
# - La pide sin mostrarla y nunca la escribe en la línea de órdenes ni en pantalla.
# - El panel no deja cambiarla: admin es un usuario reservado. Se cambia por la API
#   del indexer con su certificado de administrador, que sí puede.
# - Después pone la misma en /srv/wazuh/.env y en internal_users.yml, y recrea el
#   manager y el panel, que la usan por dentro (si no, dejarían de llegar alertas).
# - Comprueba: la nueva entra, la anterior no, y el manager vuelve a enviar al indexer.
# Ejecutar con: sudo bash /opt/homelab/stacks/wazuh/cambiar-clave-admin.sh
set -eu
umask 077

dir=/srv/wazuh
env=$dir/.env
usuarios=$dir/config/wazuh_indexer/internal_users.yml
[ -f "$env" ] && [ -f "$usuarios" ] || { echo "No está Wazuh en $dir"; exit 1; }

echo "Requisitos: 16 caracteres o más, con mayúscula, minúscula, número y símbolo."
echo "Sin espacios ni estos caracteres: \$ ' \" \` \\"
IFS= read -rs -p "Contraseña nueva: " nueva; echo
IFS= read -rs -p "Repítela: " otra; echo
[ "$nueva" = "$otra" ] || { echo "No coinciden. No se ha cambiado nada."; exit 1; }

# Todo lo que lleva la contraseña va por variables de entorno a Python, nunca como argumento.
export NUEVA="$nueva" ENV_WAZUH="$env" USUARIOS="$usuarios"
unset otra
python3 -I - <<'PY'
import os, re, sys
pw = os.environ["NUEVA"]
fallos = []
if len(pw) < 16: fallos.append("menos de 16 caracteres")
if not re.search(r"[A-Z]", pw): fallos.append("sin mayúscula")
if not re.search(r"[a-z]", pw): fallos.append("sin minúscula")
if not re.search(r"[0-9]", pw): fallos.append("sin número")
if not re.search(r"[^A-Za-z0-9]", pw): fallos.append("sin símbolo")
if re.search(r"[\s$'\"`\\]", pw): fallos.append("lleva espacios o un carácter prohibido")
if fallos:
    print("No vale: " + ", ".join(fallos) + ". No se ha cambiado nada.")
    sys.exit(1)
PY

leer() { grep "^$1=" "$env" | cut -d= -f2-; }
entra() {  # $1 contraseña: el código HTTP del panel
  printf 'user = "admin:%s"\n' "$1" | \
    curl -sk -o /dev/null -w '%{http_code}' --max-time 10 -K - https://127.0.0.1:8443/api/status
}
anterior=$(leer WAZUH_INDEXER_PASSWORD)
[ "$(entra "$anterior")" = 200 ] || { echo "Ahora mismo admin no entra con la del .env: revisa antes Wazuh."; exit 1; }

echo "== 1. Cambiarla en el indexer (API con el certificado de administrador) =="
export HASH
HASH=$(python3 -I -c 'import os, bcrypt; print(bcrypt.hashpw(os.environ["NUEVA"].encode(), bcrypt.gensalt(12)).decode().replace("$2b$", "$2y$", 1))')
python3 -I -c '
import json, os
print(json.dumps([{"op": "replace", "path": "/admin/hash", "value": os.environ["HASH"]}]))' | \
  docker exec -i wazuh-indexer curl -sk --max-time 30 \
    --cacert /usr/share/wazuh-indexer/config/certs/root-ca.pem \
    --cert /usr/share/wazuh-indexer/config/certs/admin.pem \
    --key /usr/share/wazuh-indexer/config/certs/admin-key.pem \
    -X PATCH -H 'Content-Type: application/json' \
    https://localhost:9200/_plugins/_security/api/internalusers -d @- | \
  python3 -I -c 'import json,sys; r=json.load(sys.stdin); print(r.get("status"), r.get("message")); sys.exit(r.get("status") != "OK")'

echo "== 2. La misma en .env e internal_users.yml =="
python3 -I - <<'PY'
import os, re
env, usuarios = os.environ["ENV_WAZUH"], os.environ["USUARIOS"]
t = open(env).read()
t, n = re.subn(r"(?m)^WAZUH_INDEXER_PASSWORD=.*$", lambda m: "WAZUH_INDEXER_PASSWORD=" + os.environ["NUEVA"], t)
assert n == 1, "falta WAZUH_INDEXER_PASSWORD en el .env"
with open(env + ".tmp", "w") as f: f.write(t)
os.chmod(env + ".tmp", 0o600); os.replace(env + ".tmp", env)
u = open(usuarios).read()
u, n = re.subn(r"(?ms)^(admin:\n  hash: )\S+", lambda m: m.group(1) + '"' + os.environ["HASH"] + '"', u)
assert n == 1, "no encuentro el hash de admin en internal_users.yml"
with open(usuarios + ".tmp", "w") as f: f.write(u)
os.chmod(usuarios + ".tmp", 0o644); os.replace(usuarios + ".tmp", usuarios)
print(".env e internal_users.yml al día")
PY
unset NUEVA HASH nueva

echo "== 3. Recrear el manager y el panel con la nueva =="
docker compose -f "$dir/compose.yaml" up -d 2>&1 | grep -E 'Recreat|Start' | sort -u
echo "Esperando (hasta 6 min)..."
for _ in $(seq 72); do
  [ "$(entra "$(leer WAZUH_INDEXER_PASSWORD)")" = 200 ] && \
    docker exec wazuh-manager filebeat test output 2>/dev/null | grep -q 'talk to server... OK' && break
  sleep 5
done

echo "== 4. Pruebas =="
fallos=0
comprueba() { if [ "$2" = "$3" ]; then echo "BIEN: $1"; else echo "MAL: $1 (sale $2, debía $3)"; fallos=1; fi; }
comprueba "entra con la nueva" "$(entra "$(leer WAZUH_INDEXER_PASSWORD)")" 200
comprueba "la anterior ya no entra" "$(entra "$anterior")" 401
unset anterior
manda=$(docker exec wazuh-manager filebeat test output 2>/dev/null | grep -c 'talk to server... OK' || true)
comprueba "el manager envía al indexer con la nueva" "$manda" 1
[ "$fallos" = 0 ] || { echo "ALGUNA PRUEBA FALLA: mira la guía (detección, 4.6)"; exit 1; }
echo "HECHO: guárdala en Bitwarden. El resumen y los instaladores la leen del .env."
