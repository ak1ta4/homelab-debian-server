#!/bin/bash
# Homelab: motor de IA local (Ollama) en /srv/ia-local con modelos en
# /srv/datos/ia-local, usando la RTX 3050 por CDI (ADR 0029).
# - No toca /etc/docker/daemon.json ni reinicia Docker.
# - Solo escucha en 127.0.0.1:11434.
# Ejecutar como root: sudo bash /opt/homelab/stacks/ia-local/instalar.sh
set -eu
cd "$(dirname "$0")"
srv=/srv/ia-local
datos=/srv/datos/ia-local
puerto=11434
fallos=0
bien() { echo "BIEN: $1"; }
mal() { echo "MAL: $1"; fallos=$((fallos + 1)); }

echo "== Requisitos previos =="
[ -s /var/run/cdi/nvidia.yaml ] \
  || { echo "Falta /var/run/cdi/nvidia.yaml: ejecuta antes stacks/gpu/nvidia-cdi.sh."; exit 1; }
mountpoint -q /srv/datos \
  || { echo "/srv/datos no está montado: no escribo modelos en el disco de sistema."; exit 1; }

echo "== Usuario, carpetas y .env =="
id ia-local >/dev/null 2>&1 \
  || adduser --system --group --no-create-home --home /nonexistent ia-local >/dev/null
install -d -m 755 -o root -g root "$srv"
install -d -m 700 -o ia-local -g ia-local "$datos" "$datos/models" "$datos/.ollama"
install -m 644 compose.yaml "$srv/compose.yaml"
(
  umask 077
  printf 'OLLAMA_UID=%s\nOLLAMA_GID=%s\nIA_DATOS=%s\n' \
    "$(id -u ia-local)" "$(id -g ia-local)" "$datos" > "$srv/.env.nuevo"
  mv "$srv/.env.nuevo" "$srv/.env"
)

echo "== Contenedor =="
docker compose -f "$srv/compose.yaml" up -d --quiet-pull
for _ in $(seq 60); do
  [ "$(docker inspect -f '{{.State.Health.Status}}' ia-local)" = healthy ] && break
  sleep 2
done

echo; echo "== Pruebas =="
[ "$(docker inspect -f '{{.State.Health.Status}}' ia-local)" = healthy ] \
  && bien "contenedor sano" || mal "el contenedor no está sano"
[ "$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$puerto/api/version")" = 200 ] \
  && bien "API responde en 127.0.0.1:$puerto" || mal "no responde en 127.0.0.1:$puerto"
[ "$(ss -tlnH "sport = :$puerto" | awk '{print $4}' | sort -u)" = "127.0.0.1:$puerto" ] \
  && bien "solo escucha en 127.0.0.1" || mal "escucha fuera de 127.0.0.1"
docker exec ia-local nvidia-smi -L >/dev/null 2>&1 \
  && bien "RTX 3050 visible dentro del contenedor" || mal "nvidia-smi falla dentro del contenedor"

echo; echo "== Digest de la imagen =="
docker inspect --format='{{index .RepoDigests 0}}' ollama/ollama:0.40.21 2>/dev/null || true

echo
[ "$fallos" = 0 ] && echo "HECHO: http://127.0.0.1:$puerto" || { echo "$fallos prueba(s) fallida(s)"; exit 1; }
