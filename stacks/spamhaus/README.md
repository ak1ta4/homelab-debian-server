# Spamhaus DROP: bloqueo de IPs maliciosas en nftables

Bloquea tráfico hacia y desde los rangos IPv4 de la lista oficial **Spamhaus DROP** (`https://www.spamhaus.org/drop/drop_v4.json`) en el servidor y en el tráfico reenviado del nodo de salida de Tailscale.

- **Tabla propia:** `inet homelab_spamhaus` (no toca UFW, `DOCKER-USER` ni `inet agente_salida`).
- **Seguridad:** `actualizar.py` valida cada prefijo con `ipaddress.ip_network(..., strict=True)` y acepta únicamente redes globales (`is_global`), impidiendo bloquear la LAN, loopback o Tailscale. Valida con `nft -c -f` antes de aplicar y conserva la copia local `/etc/homelab/spamhaus.nft` por si arranca sin internet.
- **Actualización:** diaria a las 06:15 (`homelab-spamhaus.timer`).
- **Instalar:** `sudo bash /opt/homelab/stacks/spamhaus/instalar.sh`
- **Quitar:** `sudo bash /opt/homelab/stacks/spamhaus/quitar.sh`
