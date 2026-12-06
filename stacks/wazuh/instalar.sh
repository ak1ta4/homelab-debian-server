#!/bin/bash
# Homelab: Wazuh de un solo nodo en local (Fase 5.9, paso 2).
# - /srv/wazuh (solo root): compose, configuración y certificados propios.
# - Contraseñas nuevas y aleatorias en /srv/wazuh/.env (600), nunca las de serie.
#   Los hashes se hacen en Python, sin que las contraseñas pasen por la línea de
#   órdenes (ps las enseñaría a cualquier usuario). No se imprime ninguna.
# - Panel solo en 127.0.0.1:8443 (se ve desde el navegador del servidor).
# - Pruebas: entra con la contraseña nueva y NO con la de serie, sin usuarios de
#   demostración, sin respuesta activa y sin puertos fuera de 127.0.0.1.
# Se puede repetir: no cambia contraseñas ni certificados que ya existan.
# Ejecutar con: sudo bash /opt/homelab/stacks/wazuh/instalar.sh
set -eu

origen=$(cd "$(dirname "$0")" && pwd)
dir=/srv/wazuh
compose="docker compose -f $dir/compose.yaml"
umask 077

echo "== 1. Carpeta y archivos =="
install -d -m 700 "$dir" "$dir/config" "$dir/config/wazuh_cluster" \
  "$dir/config/wazuh_indexer" "$dir/config/wazuh_dashboard"
install -m 644 "$origen/compose.yaml" "$origen/generate-indexer-certs.yml" "$dir/"
install -m 644 "$origen/config/certs.yml" "$dir/config/"
install -m 644 "$origen/config/wazuh_cluster/wazuh_manager.conf" "$origen/config/wazuh_cluster/homelab_rules.xml" \
  "$dir/config/wazuh_cluster/"
install -m 644 "$origen/config/wazuh_indexer/wazuh.indexer.yml" "$dir/config/wazuh_indexer/"
install -m 644 "$origen/config/wazuh_dashboard/opensearch_dashboards.yml" "$dir/config/wazuh_dashboard/"

echo; echo "== 2. Contraseñas (solo si no existen) y archivos que las llevan =="
ORIGEN="$origen" DIR="$dir" python3 -I - <<'EOF'
import os, secrets, string, random, bcrypt
dir, origen = os.environ["DIR"], os.environ["ORIGEN"]
env = f"{dir}/.env"

def nueva():
    # 24 caracteres con mayúscula, minúscula, número y símbolo (la API lo exige),
    # sin $ ni comillas, que estropearían el .env de compose o el YAML.
    resto = [secrets.choice(string.ascii_letters + string.digits) for _ in range(20)]
    resto += [secrets.choice(string.ascii_uppercase), secrets.choice(string.ascii_lowercase),
              secrets.choice(string.digits), secrets.choice(".-_+")]
    random.SystemRandom().shuffle(resto)
    return "".join(resto)

valores = {}
if os.path.exists(env):
    for linea in open(env):
        if "=" in linea:
            k, v = linea.rstrip("\n").split("=", 1)
            valores[k] = v
for k in ("WAZUH_INDEXER_PASSWORD", "WAZUH_DASHBOARD_PASSWORD", "WAZUH_API_PASSWORD"):
    if not valores.get(k):
        valores[k] = nueva()
        print(f"{k}: generada")
    else:
        print(f"{k}: ya existía, se mantiene")
with open(env + ".tmp", "w") as f:
    f.write("".join(f"{k}={v}\n" for k, v in valores.items()))
os.chmod(env + ".tmp", 0o600)
os.replace(env + ".tmp", env)

def hash_de(pw):
    # El indexer usa bcrypt; $2y$ como en el original de Wazuh.
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt(12)).decode().replace("$2b$", "$2y$", 1)

def plantilla(src, dst, cambios):
    t = open(src).read()
    for a, b in cambios.items():
        assert a in t, (src, a)
        t = t.replace(a, b)
    with open(dst + ".tmp", "w") as f:
        f.write(t)
    os.chmod(dst + ".tmp", 0o644)  # los leen los usuarios de los contenedores; la carpeta es 700
    os.replace(dst + ".tmp", dst)

usuarios = f"{dir}/config/wazuh_indexer/internal_users.yml"
if not os.path.exists(usuarios):
    plantilla(f"{origen}/config/wazuh_indexer/internal_users.yml.plantilla", usuarios,
              {"@HASH_ADMIN@": hash_de(valores["WAZUH_INDEXER_PASSWORD"]),
               "@HASH_KIBANASERVER@": hash_de(valores["WAZUH_DASHBOARD_PASSWORD"])})
    print("internal_users.yml: creado")
else:
    print("internal_users.yml: ya existía (para cambiar contraseñas, ver la guía)")
plantilla(f"{origen}/config/wazuh_dashboard/wazuh.yml.plantilla",
          f"{dir}/config/wazuh_dashboard/wazuh.yml",
          {"@API_PASSWORD@": valores["WAZUH_API_PASSWORD"]})
EOF

echo; echo "== 3. Certificados propios (solo si no existen) =="
if [ ! -f "$dir/config/wazuh_indexer_ssl_certs/root-ca.pem" ]; then
  docker compose -f "$dir/generate-indexer-certs.yml" run --rm generator 2>&1 | tail -2
fi
ls "$dir/config/wazuh_indexer_ssl_certs" | tr '\n' ' '; echo

echo; echo "== 4. Arrancar =="
$compose up -d 2>&1 | grep -vE 'Creat|Pull|Waiting' | tail -4
echo "Esperando al panel (hasta 6 min)..."
leer() { grep "^$1=" "$dir/.env" | cut -d= -f2-; }
entra() {  # $1 usuario, $2 contraseña: el código HTTP, sin poner la contraseña en la línea de órdenes
  printf 'user = "%s:%s"\n' "$1" "$2" | \
    curl -sk -o /dev/null -w '%{http_code}' --max-time 10 -K - https://127.0.0.1:8443/api/status
}
for _ in $(seq 72); do
  [ "$(entra admin "$(leer WAZUH_INDEXER_PASSWORD)")" = 200 ] && break
  sleep 5
done
echo "Esperando al manager (hasta 3 min)..."
for _ in $(seq 36); do
  [ "$(docker exec wazuh-manager /var/ossec/bin/wazuh-control status 2>/dev/null | grep -c 'is running')" -ge 8 ] && break
  sleep 5
done

echo; echo "== 5. Pruebas =="
fallos=0
comprueba() { if [ "$2" = "$3" ]; then echo "BIEN: $1"; else echo "MAL: $1 (sale $2, debía $3)"; fallos=1; fi; }
comprueba "el panel entra con la contraseña nueva" "$(entra admin "$(leer WAZUH_INDEXER_PASSWORD)")" 200
comprueba "la contraseña de serie no entra" "$(entra admin SecretPassword)" 401
usuarios=$(printf 'user = "admin:%s"\n' "$(leer WAZUH_INDEXER_PASSWORD)" | docker exec -i wazuh-indexer \
  curl -sk -K - https://localhost:9200/_plugins/_security/api/internalusers | \
  python3 -I -c 'import json,sys; print(",".join(sorted(json.load(sys.stdin))))')
comprueba "solo admin y kibanaserver en el indexer" "$usuarios" "admin,kibanaserver"
activas=$(docker exec wazuh-manager cat /var/ossec/etc/ossec.conf | \
  python3 -I -c 'import re,sys; t=re.sub(r"<!--.*?-->", "", sys.stdin.read(), flags=re.S); print(t.count("<active-response>"))')
comprueba "sin respuesta activa en el manager" "$activas" 0
fuera=$(docker ps --filter label=com.docker.compose.project=wazuh --format '{{.Ports}}' | \
  tr ',' '\n' | grep -- '->' | grep -vc '127\.0\.0\.1:' || true)
comprueba "ningún puerto fuera de 127.0.0.1" "$fuera" 0
reglas=$(printf '%s\n' '{"homelab":"antivirus","evento":"deteccion","archivo":"/x","firma":"Prueba"}' | \
  docker exec -i wazuh-manager /var/ossec/bin/wazuh-logtest 2>&1 | grep -o "id: '100202'" | head -1 || true)
comprueba "las reglas propias cargadas (antivirus, 100202)" "$reglas" "id: '100202'"
docker exec wazuh-manager /var/ossec/bin/wazuh-control status | grep -c 'is running' | \
  xargs -I{} echo "Procesos del manager en marcha: {}"
docker stats --no-stream --format '{{.Name}} {{.MemUsage}}' wazuh-manager wazuh-indexer wazuh-dashboard
[ "$fallos" = 0 ] || { echo "ALGUNA PRUEBA FALLA"; exit 1; }
echo "HECHO: Wazuh en https://127.0.0.1:8443 (usuario admin; contraseña en $dir/.env, WAZUH_INDEXER_PASSWORD)."
