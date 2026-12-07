#!/bin/bash
# Homelab: la RTX 3050 disponible para contenedores con CDI (Fase 7, IA local).
# - Instala solo nvidia-container-toolkit-base 1.20.2-1 (repositorio oficial de
#   NVIDIA). No depende de ningún paquete y no toca el driver (550.163.01).
# - Sin cambios en /etc/docker/daemon.json ni reinicio de Docker: Docker 29 trae
#   CDI activado y el paquete genera /var/run/cdi/nvidia.yaml solo.
# - El repositorio de NVIDIA queda fijado: solo puede instalar ese paquete.
# - Prueba: un contenedor sin red, sin capacidades y de solo lectura ve la GPU.
# - No reinicia nada de la pantalla ni de Sunshine.
# Ejecutar con: sudo bash /opt/homelab/stacks/gpu/nvidia-cdi.sh
set -eu

version=1.20.2-1
huella=C95B321B61E88C1809C4F759DDCAE044F796ECB0
llavero=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
lista=/etc/apt/sources.list.d/nvidia-container-toolkit.list
pin=/etc/apt/preferences.d/nvidia-container-toolkit
imagen=debian:trixie-slim@sha256:8aa5a7bf5a1955bddbe7d74fcdd0b91ab30e74362a8b73af672b0481b35b44a0
daemon=/etc/docker/daemon.json

echo "== Antes =="
for f in "$llavero" "$lista" "$pin"; do
  [ -e "$f" ] && { echo "Ya existe $f: no toco nada."; exit 1; }
done
nvidia-smi --query-gpu=name,driver_version --format=csv,noheader
antes_daemon=$(sha256sum "$daemon")
antes_ctr=$(docker ps --format '{{.Names}}' | sort | tr '\n' ' ')
echo "Contenedores: $antes_ctr"

echo; echo "== Llave del repositorio =="
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey -o "$tmp/key"
gpg --show-keys --with-colons "$tmp/key" | grep -q "^fpr:::::::::$huella:" \
  || { echo "La huella de la llave no es la esperada: no toco nada."; exit 1; }
echo "Huella correcta: $huella"
gpg --dearmor -o "$llavero" < "$tmp/key"
chmod 644 "$llavero"

echo; echo "== Repositorio, fijado a un solo paquete =="
cat > "$pin" <<'EOF'
# Homelab: del repositorio de NVIDIA solo se instala este paquete.
Package: nvidia-container-toolkit-base
Pin: origin nvidia.github.io
Pin-Priority: 500

Package: *
Pin: origin nvidia.github.io
Pin-Priority: -1
EOF
echo "deb [signed-by=$llavero] https://nvidia.github.io/libnvidia-container/stable/deb/\$(ARCH) /" > "$lista"
cat "$lista"

deshacer_repo() {
  echo "Quito el repositorio y la llave."
  rm -f "$lista" "$pin" "$llavero"
  apt-get update -qq || true
}

apt-get update -qq
apt-cache policy nvidia-container-toolkit-base nvidia-container-toolkit | grep -E '^[a-z]|Candidate|Candidato'
otro=$(apt-cache policy nvidia-container-toolkit | grep -E 'Candidate|Candidato' | awk '{print $2}')
case "$otro" in
  ""|"(none)"|"(ninguno)") ;;
  *) echo "El fijado no funciona (nvidia-container-toolkit: $otro)."; deshacer_repo; exit 1 ;;
esac

echo; echo "== Simulación =="
sim=$(apt-get -s install --no-install-recommends "nvidia-container-toolkit-base=$version" | grep -E '^(Inst|Remv|Conf)' || true)
echo "$sim"
if [ "$(echo "$sim" | grep -c '^Inst')" != 1 ] || echo "$sim" | grep -q '^Remv' \
   || ! echo "$sim" | grep -q '^Inst nvidia-container-toolkit-base '; then
  echo "Instalaría o quitaría algo más: no sigo."; deshacer_repo; exit 1
fi

echo; echo "== Instalar =="
apt-get install -y -qq --no-install-recommends "nvidia-container-toolkit-base=$version"
nvidia-ctk --version | head -1
sleep 3
systemctl --no-pager -n 0 status nvidia-cdi-refresh.service | sed -n '1,3p' || true
[ -s /var/run/cdi/nvidia.yaml ] || systemctl restart nvidia-cdi-refresh.service
ls -l /var/run/cdi/nvidia.yaml
nvidia-ctk cdi list

echo; echo "== Prueba en un contenedor aislado =="
docker run --rm --device nvidia.com/gpu=all --network none \
  --cap-drop ALL --security-opt no-new-privileges:true --read-only \
  "$imagen" nvidia-smi -L \
  || { echo "FALLA la prueba. No se ha roto nada: el resto sigue igual."; exit 1; }

echo; echo "== Nada más ha cambiado =="
[ "$(sha256sum "$daemon")" = "$antes_daemon" ] && echo "daemon.json: igual" || echo "daemon.json: CAMBIADO (revisar)"
despues_ctr=$(docker ps --format '{{.Names}}' | sort | tr '\n' ' ')
[ "$despues_ctr" = "$antes_ctr" ] && echo "Contenedores: los mismos" || echo "Contenedores: DISTINTOS ($despues_ctr)"
pgrep -x sunshine >/dev/null && echo "Sunshine: en marcha" || echo "Sunshine: PARADO (revisar)"
echo "Pantalla del portátil: $(cat /sys/class/drm/card0-eDP-1/enabled)"
echo
echo "HECHO: la GPU está disponible para contenedores con --device nvidia.com/gpu=all."
