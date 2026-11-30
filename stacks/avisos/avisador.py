#!/usr/bin/python3 -I
"""Homelab: avisos del sistema por Telegram (Fase 5.2, D).

Corre como homelab-avisos, sin privilegios. Junta lo que deja el recolector
(root, sin red) con sus propias comprobaciones, lo compara con la pasada
anterior y manda a Telegram solo los cambios: lo nuevo y lo resuelto.
Después hace ping a Healthchecks (o /fail si Telegram falló), para que un
avisador roto también se note.

  avisador.py            una pasada (la lanza el temporizador)
  avisador.py --prueba   imprime lo que mandaría, sin enviar ni guardar
  avisador.py --arranque manda "me he reiniciado"
"""
import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

CONF = "/etc/homelab/avisos/avisos.conf"
ESTADO_ROOT = "/run/homelab-avisos/estado.json"
PREVIO = "/var/lib/homelab-avisos/previo.json"
DATOS_VIEJOS = 15 * 60
EQUIPO = socket.gethostname()


def leer_conf():
    conf = {}
    with open(CONF) as f:
        for linea in f:
            linea = linea.strip()
            if linea and not linea.startswith("#") and "=" in linea:
                clave, valor = linea.split("=", 1)
                conf[clave.strip()] = valor.strip()
    return conf


def credencial(nombre):
    carpeta = os.environ.get("CREDENTIALS_DIRECTORY")
    if not carpeta:
        return None
    try:
        with open(os.path.join(carpeta, nombre)) as f:
            return f.read().strip()
    except FileNotFoundError:
        return None


def ejecutar(*orden):
    r = subprocess.run(orden, capture_output=True, text=True, timeout=30)
    return r.returncode, r.stdout


# Cada problema tiene una clave estable. Las que empiezan por "evento:" se
# avisan una vez y no tienen "resuelto".
def problemas(conf):
    p = {}

    try:
        with open(ESTADO_ROOT) as f:
            root = json.load(f)
        edad = time.time() - root.get("hora", 0)
        if edad > DATOS_VIEJOS:
            p["recolector"] = f"el recolector no actualiza desde hace {int(edad // 60)} min"
    except (OSError, ValueError) as e:
        root = {}
        p["recolector"] = f"sin datos del recolector ({e.__class__.__name__})"
    for clave, texto in (("fail2ban_error", "Fail2ban"), ("contenedores_error", "Docker"),
                         ("actualizaciones_error", "el registro de actualizaciones")):
        if root.get(clave):
            p[clave] = f"no se puede leer {texto}: {root[clave]}"
    for ip in root.get("fail2ban", []):
        p[f"f2b:{ip}"] = f"Fail2ban ha bloqueado {ip} (SSH)"
    for c in root.get("contenedores", []):
        p[f"docker:{c['nombre']}"] = f"contenedor {c['nombre']}: {c['problema']}"
    for linea in root.get("actualizaciones", []):
        p[f"evento:apt:{linea}"] = f"error en las actualizaciones: {linea}"

    if os.path.exists("/run/reboot-required"):
        try:
            with open("/run/reboot-required.pkgs") as f:
                paquetes = ", ".join(sorted(set(f.read().split())))
        except OSError:
            paquetes = "?"
        p["reinicio"] = (f"reinicio pendiente por {paquetes}. "
                         "Se reinicia solo sobre las 6:00 (ADR 0006)")

    codigo, salida = ejecutar("systemctl", "--failed", "--plain", "--no-legend", "--no-pager")
    for linea in salida.splitlines():
        if linea.split():
            unidad = linea.split()[0]
            p[f"unidad:{unidad}"] = f"servicio fallido: {unidad}"

    for raiz, _, archivos in os.walk("/sys/fs/btrfs"):
        if "error_stats" in archivos:
            with open(os.path.join(raiz, "error_stats")) as f:
                cuentas = dict(l.split() for l in f if l.strip())
            malos = {k: v for k, v in cuentas.items() if v != "0"}
            if malos:
                p[f"btrfs:{raiz}"] = "errores en el disco de datos (btrfs): " + ", ".join(
                    f"{k} {v}" for k, v in sorted(malos.items()))

    ip = conf.get("IP_SERVIDOR", "")
    respuesta = []
    for _ in range(2):
        codigo, salida = ejecutar("dig", "+short", "+time=3", "+tries=2",
                                  f"@{ip}", "example.com", "A")
        # Con +short, dig también escribe sus errores en la salida normal.
        respuesta = [l for l in salida.split() if l.count(".") == 3
                     and l.replace(".", "").isdigit()] if codigo == 0 else []
        if respuesta:
            break
        time.sleep(5)
    if not respuesta:
        p["adguard"] = f"AdGuard no responde en {ip}: la casa usa el DNS de respaldo"

    codigo, salida = ejecutar("nmcli", "-g", "DHCP4.OPTION", "device", "show",
                              conf.get("INTERFAZ", "eno1"))
    for linea in salida.splitlines():
        if linea.strip().startswith("domain_name_servers"):
            servidores = linea.split("=", 1)[1].split()
            if servidores and servidores[0] != ip:
                p["router-dns"] = ("el router reparte por DHCP otro DNS: "
                                   f"{' '.join(servidores)}. Revisar el pool (Fase 4)")
    return p


def mensaje(actuales, previos):
    if previos is None:
        cuerpo = "Avisos del sistema activados."
        if actuales:
            cuerpo += "\nAhora mismo:\n" + "\n".join(f"- {t}" for t in actuales.values())
        else:
            cuerpo += " Todo en orden."
        return cuerpo
    nuevos = [t for k, t in actuales.items() if k not in previos]
    resueltos = [t for k, t in previos.items()
                 if k not in actuales and not k.startswith("evento:")]
    partes = []
    if nuevos:
        partes.append("AVISO\n" + "\n".join(f"- {t}" for t in nuevos))
    if resueltos:
        partes.append("RESUELTO\n" + "\n".join(f"- {t}" for t in resueltos))
    return "\n\n".join(partes)


def enviar(conf, texto):
    token = credencial("telegram_token")
    if not token:
        print("Sin token (LoadCredential=telegram_token).", file=sys.stderr)
        return False
    datos = json.dumps({"chat_id": conf["CHAT_ID"], "text": f"{EQUIPO}: {texto}"[:4000],
                        "disable_web_page_preview": True}).encode()
    peticion = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage", data=datos,
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(peticion, timeout=20) as r:
            return json.load(r).get("ok", False)
    except (urllib.error.URLError, OSError, ValueError) as e:
        # Sin la URL: lleva el token.
        print(f"Telegram falló: {e.__class__.__name__} {getattr(e, 'code', '')}",
              file=sys.stderr)
        return False


def latido(bien):
    url = credencial("hc_ping")
    if not url:
        return
    try:
        urllib.request.urlopen(urllib.request.Request(
            url if bien else url + "/fail", method="HEAD"), timeout=10).close()
    except (urllib.error.URLError, OSError) as e:
        print(f"Healthchecks falló: {e.__class__.__name__}", file=sys.stderr)


def arranque(conf):
    with open("/proc/stat") as f:
        inicio = next(int(l.split()[1]) for l in f if l.startswith("btime"))
    texto = "me he reiniciado. Arranque: " + time.strftime("%Y-%m-%d %H:%M", time.localtime(inicio))
    for _ in range(6):  # la red puede tardar en estar lista
        if enviar(conf, texto):
            return
        time.sleep(20)
    sys.exit(1)


def main():
    conf = leer_conf()
    if "--arranque" in sys.argv:
        return arranque(conf)
    actuales = problemas(conf)
    try:
        with open(PREVIO) as f:
            previos = json.load(f)
    except FileNotFoundError:
        previos = None
    texto = mensaje(actuales, previos)
    if "--prueba" in sys.argv:
        print(texto or "(nada nuevo que avisar)")
        return
    bien = enviar(conf, texto) if texto else True
    if bien:
        temporal = PREVIO + ".tmp"
        with open(temporal, "w") as f:
            json.dump(actuales, f, ensure_ascii=False)
        os.replace(temporal, PREVIO)
    latido(bien)
    if not bien:
        sys.exit(1)


if __name__ == "__main__":
    main()
