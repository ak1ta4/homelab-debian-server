#!/usr/bin/python3 -I
"""Homelab: ayudante del panel (root).

El panel corre como el usuario `panel`, sin sudo ni el socket de Docker. Lo que
necesita root se lo pide a este ayudante por un socket Unix, con una lista
cerrada de verbos y sin comandos libres:

- contenedores: estado, salud, imagen, CPU y RAM de cada contenedor.
- discos: temperatura SMART al momento (sin despertar un disco en reposo).
- sistema: Fail2ban y actualizaciones pendientes (del recolector de los avisos).
- temporizadores: los del homelab, con la última y la próxima ejecución.
- accion: reiniciar, parar o arrancar un contenedor que exista, o lanzar una
  tarea de la lista TAREAS. Cada acción queda en el journal.

Solo acepta conexiones del usuario `panel` (y de root, para las pruebas).
"""
import grp
import http.client
import json
import os
import pwd
import re
import socket
import socketserver
import struct
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

SOCKET = "/run/homelab-panel-ayudante/ayudante.sock"
DOCKER = "/run/docker.sock"
DISCOS = "/var/lib/homelab-discos/resultado.json"
RECOLECTOR = "/run/homelab-avisos/estado.json"
USUARIO = "panel"
MAX_PETICION = 4096

# Tareas que se pueden lanzar desde el panel: id -> (unidad, descripción).
# Solo servicios oneshot del homelab; nada de red, SSH, firewall ni arranque.
TAREAS = {
    "antivirus": ("homelab-antivirus.service", "Análisis del antivirus"),
    "copias": ("homelab-copias.service", "Copia de seguridad"),
    "snapshots": ("homelab-snapshots.service", "Snapshots del disco de datos"),
    "discos": ("homelab-discos.service", "Comprobación SMART de los discos"),
    "aide": ("homelab-aide.service", "Comprobación de integridad (AIDE)"),
    "suricata-reglas": ("homelab-suricata-reglas.service", "Reglas de Suricata"),
    "suricata-resumen": ("homelab-suricata-resumen.service", "Resumen de Suricata"),
    "wazuh-resumen": ("homelab-wazuh-resumen.service", "Resumen de Wazuh"),
    "actualizador": ("homelab-actualizador.service", "Actualizador de contenedores"),
    "informe": ("homelab-informe.service", "Informe por Telegram"),
    "spamhaus": ("homelab-spamhaus.service", "Listas Spamhaus DROP"),
    "externa": ("homelab-externa.service", "Copias externas (AISENS)"),
    "estado-snapshot": ("homelab-estado-snapshot.service", "Snapshot de estado (agentes)"),
    "apt-nightly": ("homelab-apt-nightly.service", "Actualización APT nocturna"),
    "vaciar-papelera": ("homelab-vaciar-papelera.service", "Vaciar papelera (+14 días)"),
    "cerebro": ("homelab-cerebro-self-nourish.service", "Actualizar estado en Cerebro"),
    "descargas-cache": ("homelab-descargas-cache.service", "Caché de descargas (Radarr/Sonarr)"),
}
ACCIONES_CONTENEDOR = {"reiniciar": "restart", "parar": "stop", "arrancar": "start"}
NOMBRE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}$")


def registro(texto):
    print(texto, flush=True)


# ---------- Docker por su socket (stdlib) ----------

class DockerConexion(http.client.HTTPConnection):
    def __init__(self, espera=10):
        super().__init__("localhost", timeout=espera)

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(DOCKER)


def docker(metodo, ruta, espera=10):
    c = DockerConexion(espera)
    try:
        c.request(metodo, ruta)
        r = c.getresponse()
        cuerpo = r.read()
        return r.status, (json.loads(cuerpo) if cuerpo.strip() else None)
    finally:
        c.close()


cache = {"contenedores": [], "uso": {}, "discos": {}, "hora_uso": 0}
cerrojo = threading.Lock()


def uso_de(cid):
    """CPU y RAM de un contenedor (una muestra de Docker, unos 1-2 s)."""
    try:
        estado, s = docker("GET", f"/containers/{cid}/stats?stream=false", espera=15)
        if estado != 200 or not s:
            return cid, None
        cpu = s["cpu_stats"]
        pre = s.get("precpu_stats") or {}
        d_cpu = cpu["cpu_usage"]["total_usage"] - pre.get("cpu_usage", {}).get("total_usage", 0)
        d_sis = cpu.get("system_cpu_usage", 0) - pre.get("system_cpu_usage", 0)
        # Como docker stats: 100 % = un núcleo entero.
        n = cpu.get("online_cpus") or 1
        pct = (d_cpu / d_sis) * n * 100 if d_sis > 0 and d_cpu >= 0 else 0.0
        m = s.get("memory_stats") or {}
        usada = m.get("usage", 0) - (m.get("stats") or {}).get("inactive_file", 0)
        return cid, {"cpu": round(pct, 1), "ram": max(usada, 0), "ram_limite": m.get("limit", 0)}
    except Exception:
        return cid, None


def refrescar_contenedores():
    estado, lista = docker("GET", "/containers/json?all=1")
    if estado != 200:
        raise RuntimeError(f"Docker respondió {estado}")
    salida = []
    for c in lista:
        etiquetas = c.get("Labels") or {}
        imagen = c.get("Image", "").split("@")[0]
        texto = c.get("Status", "")
        salud = ""
        for s in ("healthy", "unhealthy", "health: starting"):
            if f"({s})" in texto:
                salud = {"healthy": "sana", "unhealthy": "enferma", "health: starting": "arrancando"}[s]
        salida.append({
            "id": c["Id"][:12],
            "nombre": (c.get("Names") or ["?"])[0].lstrip("/"),
            "estado": c.get("State", ""),
            "texto": texto,
            "salud": salud,
            "imagen": imagen,
            "proyecto": etiquetas.get("com.docker.compose.project", ""),
            "creado": c.get("Created", 0),
            "puertos": sorted({p["PublicPort"] for p in c.get("Ports") or [] if p.get("PublicPort") and p.get("IP") in ("0.0.0.0", "", None)}),
        })
    salida.sort(key=lambda x: (x["proyecto"], x["nombre"]))
    with cerrojo:
        cache["contenedores"] = salida


def refrescar_uso():
    with cerrojo:
        activos = [c["id"] for c in cache["contenedores"] if c["estado"] == "running"]
    with ThreadPoolExecutor(max_workers=8) as ex:
        resultados = dict(ex.map(uso_de, activos))
    with cerrojo:
        cache["uso"] = {k: v for k, v in resultados.items() if v}
        cache["hora_uso"] = time.time()


def temperatura_smart(disco):
    tipo = disco.get("tipo") or "auto"
    if not re.match(r"^[a-z0-9,]+$", tipo) or not re.match(r"^/dev/[a-z0-9]+$", disco.get("dispositivo", "")):
        return None
    try:
        r = subprocess.run(["/usr/sbin/smartctl", "-j", "-n", "standby", "-d", tipo, "-A", disco["dispositivo"]],
                           capture_output=True, text=True, timeout=30)
        datos = json.loads(r.stdout or "{}")
    except Exception:
        return None
    if r.returncode & 2 and "standby" in (r.stdout or "").lower():
        return {"reposo": True}
    t = (datos.get("temperature") or {}).get("current")
    return {"temperatura": t} if t is not None else None


def refrescar_discos():
    try:
        with open(DISCOS) as f:
            lista = json.load(f).get("discos", [])
    except (OSError, ValueError):
        lista = []
    vivos = {}
    for d in lista:
        vivos[d.get("nombre", d.get("dispositivo"))] = temperatura_smart(d)
    with cerrojo:
        cache["discos"] = {"hora": time.time(), "vivos": vivos}


def bucle(funcion, cada):
    while True:
        try:
            funcion()
        except Exception as e:
            registro(f"ayudante: fallo en {funcion.__name__}: {e}")
        time.sleep(cada)


# ---------- Verbos ----------

def v_contenedores(_):
    with cerrojo:
        uso = cache["uso"]
        lista = [dict(c, uso=uso.get(c["id"])) for c in cache["contenedores"]]
        return {"contenedores": lista, "hora_uso": cache["hora_uso"]}


def v_discos(_):
    with cerrojo:
        return dict(cache["discos"])


def v_sistema(_):
    try:
        with open(RECOLECTOR) as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = {}
    orca_estado = None
    try:
        r = subprocess.run(["systemctl", "is-active", "orca-server.service"],
                           capture_output=True, text=True, timeout=5)
        orca_estado = (r.stdout or "").strip() or None
    except Exception:
        orca_estado = None
    return {"hora": d.get("hora", 0), "fail2ban": d.get("fail2ban", []),
            "actualizaciones": d.get("actualizaciones", []),
            "orca_estado": orca_estado}


def v_temporizadores(_):
    r = subprocess.run(["systemctl", "list-timers", "--all", "--output=json", "homelab-*", "orca-*"],
                       capture_output=True, text=True, timeout=20)
    temporizadores = json.loads(r.stdout or "[]")
    unidades = sorted({t.get("activates", "") for t in temporizadores if t.get("activates")})
    detalle = {}
    if unidades:
        r = subprocess.run(["systemctl", "show", "-p", "Id,ActiveState,Result,ExecMainStatus,"
                            "ExecMainStartTimestampMonotonic,ExecMainExitTimestampMonotonic,ExecMainStartTimestamp,Description",
                            "--timestamp=unix", *unidades], capture_output=True, text=True, timeout=20)
        for bloque in r.stdout.strip().split("\n\n"):
            campos = dict(l.split("=", 1) for l in bloque.splitlines() if "=" in l)
            if campos.get("Id"):
                detalle[campos["Id"]] = campos
    tareas = {u: k for k, (u, _) in TAREAS.items()}
    salida = []
    for t in temporizadores:
        u = t.get("activates", "")
        d = detalle.get(u, {})
        ini = int(d.get("ExecMainStartTimestampMonotonic") or 0)
        fin = int(d.get("ExecMainExitTimestampMonotonic") or 0)
        inicio_real = d.get("ExecMainStartTimestamp", "").lstrip("@")
        ultima = max((t.get("last") or 0) / 1e6, float(inicio_real) if inicio_real.isdigit() else 0)
        salida.append({
            "unidad": u, "descripcion": d.get("Description", ""),
            "proxima": (t.get("next") or 0) / 1e6, "ultima": ultima,
            "activa": d.get("ActiveState", ""), "resultado": d.get("Result", ""),
            "codigo": d.get("ExecMainStatus", ""),
            "duracion": round((fin - ini) / 1e6) if fin > ini else None,
            "tarea": tareas.get(u),
        })
    return {"temporizadores": salida,
            "tareas": {k: {"unidad": u, "descripcion": d} for k, (u, d) in TAREAS.items()}}


def v_accion(p):
    tipo = p.get("tipo")
    quien = str(p.get("quien", "?"))[:64]
    if tipo in ACCIONES_CONTENEDOR:
        nombre = str(p.get("contenedor", ""))
        if not NOMBRE.match(nombre):
            return {"ok": False, "error": "nombre de contenedor no válido"}
        with cerrojo:
            existe = next((c for c in cache["contenedores"] if c["nombre"] == nombre), None)
        if not existe:
            return {"ok": False, "error": "ese contenedor no existe"}
        registro(f"ayudante: ACCIÓN {tipo} del contenedor {nombre}, pedida por {quien}")
        estado, cuerpo = docker("POST", f"/containers/{existe['id']}/{ACCIONES_CONTENEDOR[tipo]}?t=30", espera=90)
        ok = estado in (204, 304)
        if ok:
            refrescar_contenedores()
        registro(f"ayudante: {tipo} {nombre}: {'hecho' if ok else f'falló ({estado})'}")
        return {"ok": ok, "error": None if ok else (cuerpo or {}).get("message", f"Docker respondió {estado}")}
    if tipo == "tarea":
        clave = str(p.get("tarea", ""))
        if clave not in TAREAS:
            return {"ok": False, "error": "esa tarea no está en la lista"}
        unidad = TAREAS[clave][0]
        registro(f"ayudante: ACCIÓN lanzar {unidad}, pedida por {quien}")
        r = subprocess.run(["systemctl", "start", "--no-block", unidad], capture_output=True, text=True, timeout=30)
        ok = r.returncode == 0
        registro(f"ayudante: lanzar {unidad}: {'hecho' if ok else 'falló: ' + r.stderr.strip()[:200]}")
        return {"ok": ok, "error": None if ok else r.stderr.strip()[:200]}
    return {"ok": False, "error": "acción desconocida"}


VERBOS = {"contenedores": v_contenedores, "discos": v_discos, "sistema": v_sistema,
          "temporizadores": v_temporizadores, "accion": v_accion}


class Atiende(socketserver.StreamRequestHandler):
    def handle(self):
        cred = self.request.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
        _, uid, _ = struct.unpack("3i", cred)
        if uid not in (0, self.server.uid_panel):
            registro(f"ayudante: rechazado el uid {uid}")
            return
        self.request.settimeout(10)
        try:
            linea = self.rfile.readline(MAX_PETICION + 1)
            if len(linea) > MAX_PETICION:
                raise ValueError("petición demasiado larga")
            p = json.loads(linea)
            verbo = VERBOS.get(p.get("verbo")) if isinstance(p, dict) else None
            if not verbo:
                raise ValueError("verbo desconocido")
            respuesta = verbo(p)
        except Exception as e:
            respuesta = {"ok": False, "error": str(e)[:200]}
        self.wfile.write(json.dumps(respuesta, ensure_ascii=False).encode() + b"\n")


class Servidor(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True


def main():
    uid_panel = pwd.getpwnam(USUARIO).pw_uid
    gid_panel = grp.getgrnam(USUARIO).gr_gid
    carpeta = os.path.dirname(SOCKET)
    os.chown(carpeta, 0, gid_panel)
    os.chmod(carpeta, 0o750)
    if os.path.exists(SOCKET):
        os.unlink(SOCKET)
    viejo = os.umask(0o117)
    servidor = Servidor(SOCKET, Atiende)
    os.umask(viejo)
    os.chown(SOCKET, 0, gid_panel)
    os.chmod(SOCKET, 0o660)
    servidor.uid_panel = uid_panel
    for funcion, cada in ((refrescar_contenedores, 5), (refrescar_uso, 20), (refrescar_discos, 300)):
        threading.Thread(target=bucle, args=(funcion, cada), daemon=True).start()
    registro("ayudante: escuchando en " + SOCKET)
    servidor.serve_forever()


if __name__ == "__main__":
    sys.exit(main())
