#!/bin/bash
# Homelab: crea (o cambia) el usuario del panel: nombre, contraseña y TOTP.
# - Lo ejecuta el dueño: sudo bash /opt/homelab/stacks/panel/usuario.sh
# - La contraseña se pide sin mostrarla y se guarda con argon2. El secreto TOTP se
#   genera aquí, se enseña como QR en esta terminal y se guarda solo si el código
#   de la app es correcto. Nada pasa por la línea de órdenes.
# - Al terminar cierra todas las sesiones abiertas del panel.
set -eu
umask 077
estado=/var/lib/homelab-panel
[ -d "$estado" ] || { echo "No está el panel instalado (falta $estado)."; exit 1; }
[ "$(id -u)" = 0 ] || { echo "Ejecútalo con sudo."; exit 1; }

read -r -p "Usuario del panel: " usuario
[[ "$usuario" =~ ^[a-zA-Z0-9._-]{3,32}$ ]] || { echo "Usa de 3 a 32 letras, números, punto, guion o guion bajo."; exit 1; }
echo "Contraseña: 14 caracteres o más (mejor una frase o una de Bitwarden)."
IFS= read -rs -p "Contraseña: " clave; echo
IFS= read -rs -p "Repítela: " otra; echo
[ "$clave" = "$otra" ] || { echo "No coinciden. No se ha cambiado nada."; exit 1; }
[ "${#clave}" -ge 14 ] || { echo "Tiene menos de 14 caracteres. No se ha cambiado nada."; exit 1; }
unset otra

export USUARIO_PANEL="$usuario" CLAVE_PANEL="$clave" ESTADO_PANEL="$estado"
unset clave
# El programa va en -c, no por la entrada estándar: así input() lee del teclado.
programa=$(cat <<'PY'
import json, os, pwd, sqlite3, subprocess
import pyotp
from argon2 import PasswordHasher

usuario = os.environ["USUARIO_PANEL"]
secreto = pyotp.random_base32()
uri = pyotp.TOTP(secreto).provisioning_uri(name=usuario, issuer_name="Homelab panel")
print("\nEscanea este QR con tu app de códigos (la misma que usas para el SSH):\n", flush=True)
# qrencode lee el enlace de la entrada estándar, no de la línea de órdenes.
subprocess.run(["qrencode", "-t", "ANSIUTF8", "-m", "2", "-o", "-"], input=uri.encode(), check=True)
print("Si no puedes escanearlo, mete esta clave a mano:", secreto)
print("No compartas el QR ni la clave con nadie, tampoco con un agente de IA.")
for intento in range(3):
    try:
        codigo = input("\nCódigo de 6 cifras que muestra la app: ").strip()
    except EOFError:
        print("\nNo se ha guardado nada.")
        raise SystemExit(1)
    if pyotp.TOTP(secreto).verify(codigo, valid_window=1):
        break
    print("No coincide. Revisa la hora del móvil y prueba otra vez.")
else:
    print("No se ha guardado nada.")
    raise SystemExit(1)
datos = {"usuario": usuario, "hash": PasswordHasher().hash(os.environ["CLAVE_PANEL"]), "totp": secreto}
ruta = os.path.join(os.environ["ESTADO_PANEL"], "usuario.json")
p = pwd.getpwnam("panel")
with open(ruta + ".tmp", "w") as f:
    json.dump(datos, f)
os.chown(ruta + ".tmp", p.pw_uid, p.pw_gid)
os.chmod(ruta + ".tmp", 0o600)
os.replace(ruta + ".tmp", ruta)
bd = os.path.join(os.environ["ESTADO_PANEL"], "panel.db")
if os.path.exists(bd):
    with sqlite3.connect(bd) as c:
        c.execute("DELETE FROM sesiones")
        c.execute("DELETE FROM ajustes WHERE clave = 'totp_ultimo'")
    for f in (bd, bd + "-wal", bd + "-shm"):
        if os.path.exists(f):
            os.chown(f, p.pw_uid, p.pw_gid)
print(f"\nHECHO: usuario {usuario} guardado y sesiones cerradas.")
print("Guarda la contraseña en Bitwarden. Entra en https://homelab.home.arpa:8800")
PY
)
python3 -I -c "$programa"
