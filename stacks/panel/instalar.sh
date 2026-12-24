#!/bin/bash
# Homelab: instala o actualiza el panel propio (Fase 5, 5.11). Se puede repetir.
# Ejecutar con: sudo bash /opt/homelab/stacks/panel/instalar.sh
# - Paquetes de Debian (Starlette, Uvicorn, pyotp, argon2 y qrencode), sin recomendados.
# - Usuario de sistema `panel`, código en /usr/local/lib/homelab-panel (de root).
# - Certificado propio en /etc/homelab-panel (si no hay o caduca en menos de 30 días).
# - Ayudante (root) y panel (panel), con su sandbox de systemd.
# - UFW: el 443 (panel) y el 80 (redirección al 443) solo desde la red de casa y la
#   tailnet (confirmado por el dueño). Quita las reglas del 8800, el puerto de antes.
# - Pruebas al final.
set -eu
origen=$(cd "$(dirname "$0")" && pwd)
destino=/usr/local/lib/homelab-panel
certs=/etc/homelab-panel
puerto=443
redireccion=80
antiguo=8800
[ "$(id -u)" = 0 ] || { echo "Ejecútalo con sudo."; exit 1; }

echo "== 1. Paquetes =="
DEBIAN_FRONTEND=noninteractive apt-get install -y -q --no-install-recommends python3-starlette \
  python3-uvicorn python3-pyotp python3-argon2 qrencode smartmontools openssl >/dev/null
echo "bien"

echo "== 2. Usuario panel =="
id panel >/dev/null 2>&1 || adduser --system --group --no-create-home --home /nonexistent panel >/dev/null
id panel

echo "== 3. Código =="
nuevo=$(mktemp -d)
install -d -m 755 "$nuevo/panel" "$nuevo/web"
install -m 644 "$origen"/panel/*.py "$nuevo/panel/"
install -m 755 "$origen/arranque.py" "$origen/ayudante.py" "$nuevo/"
install -m 644 "$origen/servicios.json" "$nuevo/"
# {dominio}: dominio propio en /srv/caddy/.env (no va al repositorio).
# {tailnet}: nombre del servidor en la tailnet (no va al repositorio).
dominio=$(awk -F= '$1=="DOMINIO"{print $2}' /srv/caddy/.env 2>/dev/null || true)
ts_nombre=$(tailscale status --json 2>/dev/null | python3 -c 'import json,sys; print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))' 2>/dev/null || true)
python3 - "$nuevo/servicios.json" "$ts_nombre" "$dominio" <<'PY'
import json, sys
ruta, nombre, dom = sys.argv[1], sys.argv[2], sys.argv[3]
with open(ruta) as f:
    grupos = json.load(f)
for g in grupos:
    g["servicios"] = [s for s in g["servicios"] if (nombre or "{tailnet}" not in s.get("url", "")) and (dom or "{dominio}" not in s.get("url", ""))]
    for s in g["servicios"]:
        if "url" in s:
            s["url"] = s["url"].replace("{tailnet}", nombre).replace("{dominio}", dom)
with open(ruta, "w") as f:
    json.dump(grupos, f, ensure_ascii=False, indent=1)
PY
cp -r "$origen"/web/. "$nuevo/web/"
find "$nuevo" -type d -exec chmod 755 {} + ; find "$nuevo/web" "$nuevo/panel" -type f -exec chmod 644 {} +
chown -R root:root "$nuevo"
rm -rf "$destino.anterior"; [ -d "$destino" ] && mv "$destino" "$destino.anterior"
mv "$nuevo" "$destino"
echo "en $destino"

echo "== 4. Certificado =="
install -d -m 750 -o root -g panel "$certs"
if ! openssl x509 -checkend $((30 * 86400)) -noout -in "$certs/certificado.pem" 2>/dev/null; then
  lan=$(ip -4 -o addr show eno1 | awk '{print $4}' | cut -d/ -f1 | head -1)
  ts=$(tailscale ip -4 2>/dev/null | head -1 || true)
  san="DNS:homelab.home.arpa,DNS:homelab${lan:+,IP:$lan}${ts:+,IP:$ts}"
  openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -sha256 -days 825 -nodes \
    -subj "/CN=homelab.home.arpa/O=Homelab panel" -addext "subjectAltName=$san" \
    -addext "extendedKeyUsage=serverAuth" -keyout "$certs/clave.pem" -out "$certs/certificado.pem" 2>/dev/null
  chown root:panel "$certs/clave.pem" "$certs/certificado.pem"
  chmod 640 "$certs/clave.pem"; chmod 644 "$certs/certificado.pem"
  echo "nuevo, válido 825 días"
else
  echo "el que había sigue valiendo"
fi
openssl x509 -noout -fingerprint -sha256 -in "$certs/certificado.pem"

echo "== 5. Servicios =="
install -m 644 "$origen/homelab-panel-ayudante.service" "$origen/homelab-panel.service" /etc/systemd/system/
systemctl daemon-reload
systemctl enable -q homelab-panel-ayudante.service homelab-panel.service
systemctl restart homelab-panel-ayudante.service
sleep 2
systemctl restart homelab-panel.service
echo "arrancados"

echo "== 6. Firewall (UFW) =="
dropin=/etc/systemd/system/homelab-panel.service.d/detras-de-caddy.conf
detras_caddy=0
test_puerto=$puerto
if [ -f "$dropin" ] && grep -q '^Environment=PANEL_REDIRECCION=0' "$dropin"; then
  detras_caddy=1
  test_puerto=$(awk -F= '$1=="Environment=PANEL_PUERTO"{print $2}' "$dropin" | tail -1)
  test_puerto=${test_puerto:-8800}
  echo "INFO: panel detrás de Caddy en 127.0.0.1:$test_puerto (no se toca UFW)"
else
  red=$(ip -4 -o route show dev eno1 scope link | awk '{print $1}' | head -1)
  [ -n "$red" ] || { echo "No encuentro la red de eno1"; exit 1; }
  copia=/var/backups/homelab-ufw-$(date +%Y%m%d-%H%M%S)
  install -d -m 700 "$copia"; cp -a /etc/ufw/user.rules /etc/ufw/user6.rules "$copia/"
  echo "copia de las reglas en $copia"
  for p in "$puerto" "$redireccion"; do
    ufw status | grep -Eq "^$p/tcp +ALLOW( IN)? +$red" || ufw allow from "$red" to any port "$p" proto tcp comment 'Panel desde casa' >/dev/null
    ufw status | grep -Eq "^$p/tcp on tailscale0 +ALLOW( IN)? " || ufw allow in on tailscale0 to any port "$p" proto tcp comment 'Panel tailnet' >/dev/null
  done
  ufw delete allow from "$red" to any port "$antiguo" proto tcp >/dev/null 2>&1 || true
  ufw delete allow in on tailscale0 to any port "$antiguo" proto tcp >/dev/null 2>&1 || true
  ufw status | grep -E "^($puerto|$redireccion|$antiguo)[/ ]" | sed -E "s#$red#<RED_LAN>#"
fi

echo "== 7. Pruebas =="
fallos=0
comprueba() { if [ "$2" = "$3" ]; then echo "BIEN: $1"; else echo "MAL: $1 (sale $2, debía $3)"; fallos=1; fi; }
for _ in $(seq 30); do curl -sk -o /dev/null --max-time 2 "https://127.0.0.1:$test_puerto/entrar" && break; sleep 1; done
s=/run/homelab-panel-ayudante/ayudante.sock
comprueba "socket del ayudante 660 root:panel" "$(stat -c '%a %U:%G' "$s")" "660 root:panel"
n=$(printf '{"verbo":"contenedores"}\n' | python3 -I -c '
import json, socket, sys
c = socket.socket(socket.AF_UNIX); c.connect(sys.argv[1]); c.sendall(sys.stdin.buffer.read())
print(len(json.loads(c.makefile().readline())["contenedores"]))' "$s")
comprueba "el ayudante ve los contenedores" "$([ "$n" -gt 0 ] && echo si || echo "no ($n)")" si
# setpriv y no runuser: runuser abre una sesión PAM de nobody, que Wazuh avisa como
# grave (regla 40101, «System user successfully logged»).
otro=$(setpriv --reuid=nobody --regid=nogroup --clear-groups -- python3 -I -c '
import socket, sys
try:
    c = socket.socket(socket.AF_UNIX); c.connect(sys.argv[1]); print("entra")
except OSError: print("no entra")' "$s")
comprueba "otro usuario no llega al ayudante" "$otro" "no entra"
mal=$(printf '{"verbo":"accion","tipo":"borrar","contenedor":"x"}\n' | python3 -I -c '
import json, socket, sys
c = socket.socket(socket.AF_UNIX); c.connect(sys.argv[1]); c.sendall(sys.stdin.buffer.read())
print(json.loads(c.makefile().readline())["ok"])' "$s")
comprueba "el ayudante rechaza una acción fuera de la lista" "$mal" "False"
comprueba "la página de entrada responde por HTTPS" "$(curl -sk -o /dev/null -w '%{http_code}' "https://127.0.0.1:$test_puerto/entrar")" 200
comprueba "sin sesión no hay datos" "$(curl -sk -o /dev/null -w '%{http_code}' "https://127.0.0.1:$test_puerto/api/estado")" 401
comprueba "sin sesión no hay acciones" "$(curl -sk -o /dev/null -w '%{http_code}' -X POST -H 'Content-Type: application/json' "https://127.0.0.1:$test_puerto/api/accion" -d '{}')" 401
comprueba "cabecera CSP" "$(curl -sk -D - -o /dev/null "https://127.0.0.1:$test_puerto/entrar" | grep -ci '^content-security-policy: default-src .self.')" 1
comprueba "el panel corre como panel" "$(ps -o user= -p "$(systemctl show -p MainPID --value homelab-panel.service)")" panel
if [ "$detras_caddy" = 1 ]; then
  comprueba "solo localhost en el $test_puerto" "$(ss -ltnH "sport = :$test_puerto" | awk '{print $4}' | sort -u | tr '\n' ' ')" "127.0.0.1:$test_puerto "
else
  comprueba "solo IPv4 en el $puerto" "$(ss -ltnH "sport = :$puerto" | awk '{print $4}' | sort -u | tr '\n' ' ')" "0.0.0.0:$puerto "
  comprueba "el $redireccion redirige al panel" "$(curl -s -o /dev/null -w '%{http_code} %{redirect_url}' -H 'Host: homelab.home.arpa' "http://127.0.0.1:$redireccion/x")" "308 https://homelab.home.arpa/x"
  comprueba "reglas UFW de la red de casa (443 y 80)" "$(ufw status | grep -Ec "^($puerto|$redireccion)/tcp +ALLOW( IN)? +$red")" 2
  comprueba "reglas UFW de la tailnet (443 y 80)" "$(ufw status | grep -Ec "^($puerto|$redireccion)/tcp on tailscale0 +ALLOW( IN)? ")" 2
  comprueba "sin reglas del $antiguo" "$(ufw status | grep -Ec "^$antiguo/tcp")" 0
fi
gpu=$(ls -d /sys/bus/pci/drivers/nvidia/0000:* 2>/dev/null | head -1)
if [ -n "$gpu" ]; then
  sleep 6
  echo "INFO: la RTX 3050 está '$(cat "$gpu/power/runtime_status")' con el panel en marcha (suspended = en reposo, sin despertarla)"
fi
for u in homelab-panel.service homelab-panel-ayudante.service; do
  echo "INFO: aislamiento de $u: $(systemd-analyze security "$u" 2>/dev/null | tail -1 | awk '{print $(NF-2), $(NF-1)}') (0 = muy aislado, 10 = nada)"
done
[ -f /var/lib/homelab-panel/usuario.json ] || echo "FALTA: crea tu usuario con sudo bash $origen/usuario.sh"
[ "$fallos" = 0 ] || { echo "ALGUNA PRUEBA FALLA: mira journalctl -u homelab-panel -u homelab-panel-ayudante"; exit 1; }
echo "HECHO: panel en https://homelab.home.arpa"
