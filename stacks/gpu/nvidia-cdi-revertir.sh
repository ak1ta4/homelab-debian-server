#!/bin/bash
# Homelab: deshace nvidia-cdi.sh. No toca el driver.
# Ejecutar con: sudo bash /opt/homelab/stacks/gpu/nvidia-cdi-revertir.sh
set -eu
apt-get purge -y -qq nvidia-container-toolkit-base || true
rm -f /etc/apt/sources.list.d/nvidia-container-toolkit.list \
  /etc/apt/preferences.d/nvidia-container-toolkit \
  /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg \
  /var/run/cdi/nvidia.yaml
rm -rf /etc/nvidia-container-runtime /etc/nvidia-container-toolkit
apt-get update -qq
dpkg -l | grep -c nvidia-container || true
echo "HECHO: quitado. El driver sigue: $(nvidia-smi --query-gpu=driver_version --format=csv,noheader)"
