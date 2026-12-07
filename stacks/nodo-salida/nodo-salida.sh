#!/bin/bash
# Homelab: el servidor como nodo de salida de Tailscale. Cada dispositivo
# elige en su app si su tráfico de internet sale por el servidor, para que
# Suricata lo vea. Al resto de la casa no le cambia nada. Como root:
#   bash nodo-salida.sh activar   lo ofrece a la tailnet (luego se aprueba en la consola)
#   bash nodo-salida.sh quitar    deja de ofrecerlo; el servidor queda como antes
#   bash nodo-salida.sh estado    cómo está y cuánto tráfico ha pasado
# Solo IPv4: el servidor no tiene IPv6 público en casa, y activar el reenvío
# IPv6 haría que el núcleo dejara de aceptar los anuncios del router.
set -eu
cd "$(dirname "$0")"
sysctl_=/etc/sysctl.d/99-tailscale.conf
unidad=homelab-nodo-salida.service
nat=(-s 100.64.0.0/10 -o eno1 -j MASQUERADE)
fallos=0
bien() { echo "BIEN: $1"; }
mal() { echo "MAL: $1"; fallos=$((fallos + 1)); }

rutas() { tailscale debug prefs | python3 -c 'import json,sys; print(" ".join(json.load(sys.stdin).get("AdvertiseRoutes") or []))'; }

estado() {
  echo "Rutas ofrecidas: $(rutas)"
  echo "Reenvío IPv4: $(cat /proc/sys/net/ipv4/ip_forward)  IPv6: $(cat /proc/sys/net/ipv6/conf/all/forwarding)"
  echo "Servicio del NAT: $(systemctl is-active $unidad 2>/dev/null || true)"
  iptables -t nat -L POSTROUTING -v -n -x | awk '$3 == "MASQUERADE" && $8 == "100.64.0.0/10" {print "Conexiones que han salido por el servidor desde que se puso la regla: " $1}'
  echo "Equipos usándolo ahora (conexiones abiertas hacia internet, por IP de la tailnet):"
  awk '{s = ""; d = ""
        for (i = 1; i <= NF; i++) {
          if (s == "" && $i ~ /^src=/) s = substr($i, 5)
          else if (d == "" && $i ~ /^dst=/) d = substr($i, 5)
        }
        if (s ~ /^100\./ && d !~ /^(100\.|192\.168\.|127\.|10\.|172\.)/) print s}' /proc/net/nf_conntrack 2>/dev/null \
    | sort | uniq -c | sort -rn | head || true
}

case "${1:-}" in
  activar)
    echo "== Reenvío IPv4, también tras reiniciar =="
    printf '%s\n' "# Homelab: nodo de salida de Tailscale (stacks/nodo-salida). Solo IPv4." \
      "# Docker ya lo activa al arrancar; aquí queda fijo aunque Docker no arranque." \
      "net.ipv4.ip_forward = 1" > "$sysctl_"
    sysctl -q -p "$sysctl_"
    echo "== NAT solo de la tailnet hacia eno1 =="
    install -m 644 "$unidad" "/etc/systemd/system/$unidad"
    systemctl daemon-reload
    systemctl enable -q "$unidad"
    systemctl restart "$unidad"
    echo "== Ofrecerlo a la tailnet =="
    tailscale set --advertise-exit-node 2>&1 | grep -v -i 'snat-subnet-routes' || true
    sleep 2
    ;;
  quitar)
    tailscale set --advertise-exit-node=false
    systemctl disable -q --now "$unidad" 2>/dev/null || true
    rm -f "/etc/systemd/system/$unidad" "$sysctl_"
    systemctl daemon-reload
    echo "Quitado. El reenvío IPv4 sigue activo mientras Docker lo necesite."
    estado
    exit 0
    ;;
  estado) estado; exit 0 ;;
  *) echo "Uso: bash $0 activar|quitar|estado"; exit 1 ;;
esac

echo "== Comprobaciones =="
r=$(rutas)
[[ " $r " == *" 0.0.0.0/0 "* ]] && bien "ofrece la salida a internet por IPv4 ($r)" || mal "no ofrece 0.0.0.0/0: $r"
[ "$(cat /proc/sys/net/ipv4/ip_forward)" = 1 ] && bien "reenvío IPv4 activo" || mal "reenvío IPv4 apagado"
[ "$(cat /proc/sys/net/ipv6/conf/all/forwarding)" = 0 ] && bien "reenvío IPv6 sin tocar" || mal "reenvío IPv6 activo"
iptables -t nat -C POSTROUTING "${nat[@]}" 2>/dev/null && bien "NAT solo de la tailnet hacia eno1" || mal "falta el NAT de la tailnet"
[ "$(iptables -t nat -S POSTROUTING | grep -c -- '-s 100.64.0.0/10 -o eno1 -j MASQUERADE')" = 1 ] && bien "la regla de NAT está una sola vez" || mal "la regla de NAT está repetida"
tailscale debug prefs | grep -q '"NoSNAT": true' && bien "los contenedores siguen viendo la IP de cada dispositivo (NoSNAT)" || mal "NoSNAT cambiado"
iptables -S FORWARD | head -1 | grep -q 'DROP' && bien "reenviar sigue cortado por defecto" || mal "la política de FORWARD no es DROP"
iptables -S ts-forward | grep -q -- '-i tailscale0 -j MARK' && bien "solo se reenvía lo que entra por Tailscale" || mal "faltan las reglas de Tailscale"
ufw status verbose | grep -q 'deny (routed)' && bien "UFW sigue negando el reenvío" || mal "UFW ya no niega el reenvío"
curl -s -o /dev/null -m 10 -w '%{http_code}' https://deb.debian.org/ | grep -q '^[23]' && bien "el servidor sigue saliendo a internet" || mal "el servidor no sale a internet"
# Dos avisos de Tailscale son esperados: el NAT lo pone la regla propia, y
# el reenvío IPv6 queda apagado a propósito. Cualquier otro se enseña.
tailscale status --json | python3 -c '
import json, sys
h = json.load(sys.stdin).get("Health") or []
otros = [a for a in h if "snat-subnet-routes" not in a and "IP forwarding is disabled" not in a]
print("Avisos de Tailscale:", otros if otros else "solo los dos esperados (NAT propio e IPv6)")'
echo
[ "$fallos" -eq 0 ] && echo "HECHO. Falta aprobarlo en la consola (Edit route settings, Use as exit node)." || { echo "$fallos fallos"; exit 1; }
