# Nodo de salida de Tailscale

El servidor como nodo de salida: cada dispositivo elige en su app de Tailscale si su tráfico de internet pasa por el servidor, donde lo ve Suricata.

- `nodo-salida.sh activar|quitar|estado`: lo pone, lo quita y enseña quién lo usa. Como root. Las dos direcciones están probadas.
- `homelab-nodo-salida.service`: la regla de NAT, solo para lo que sale de la tailnet hacia `eno1`. El NAT de Tailscale sigue apagado para que AdGuard vea la IP de cada dispositivo.

Solo IPv4. Guía: [`docs/03-acceso-remoto.md`, 4.7](../../docs/03-acceso-remoto.md#47-nodo-de-salida-el-tráfico-de-un-dispositivo-por-el-servidor). Decisión: [ADR 0026](../../docs/decisiones/0026-nodo-de-salida-por-dispositivo.md).
