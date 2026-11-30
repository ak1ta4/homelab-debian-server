#!/usr/bin/python3 -I
"""Homelab: recoge lo que solo root puede leer para los avisos (Fase 5.2, D).

Corre como root, sin red (PrivateNetwork=yes) y sin el token de Telegram.
Escribe en /run/homelab-avisos/estado.json solo hechos sin secretos: IPs
bloqueadas por Fail2ban, contenedores (nombre, estado, salud, CPU, RAM,
imagen y reinicios) y líneas de error de las actualizaciones automáticas.
El avisador y el bot, sin privilegios, lo leen.

  recolector.py           estado.json (cada minuto)
  recolector.py --diario  diario.json, las últimas 24 h del registro para el
                          informe diario (F): SSH, Fail2ban, firewall,
                          errores y arranques
"""
import datetime
import ipaddress
import json
import os
import re
import subprocess
import sys
import time

SALIDA = "/run/homelab-avisos/estado.json"
SALIDA_DIARIO = "/run/homelab-avisos/diario.json"
LOG_FAIL2BAN = "/var/log/fail2ban.log"
APAGADO = ("Journal stopped", "Shutting down.", "System Reboot", "System Power Off")
LOG_ACTUALIZACIONES = "/var/log/unattended-upgrades/unattended-upgrades.log"
DIAS_ACTUALIZACIONES = 2
POLITICAS_SIEMPRE = {"always", "unless-stopped"}


def ejecutar(*orden, espera=30):
    r = subprocess.run(orden, capture_output=True, text=True, timeout=espera)
    if r.returncode != 0:
        lineas = (r.stderr or r.stdout).strip().splitlines()
        raise RuntimeError(lineas[-1] if lineas else f"código {r.returncode}")
    return r.stdout


def fail2ban():
    salida = ejecutar("fail2ban-client", "status", "sshd")
    m = re.search(r"Banned IP list:\s*(.*)", salida)
    return sorted(m.group(1).split()) if m else []


def contenedores():
    """Devuelve (problemas, todos). "todos" es para las consultas del bot."""
    ids = ejecutar("docker", "ps", "-aq").split()
    if not ids:
        return [], []
    formato = ("{{.Name}}|{{.State.Status}}|{{.State.ExitCode}}|"
               "{{if .State.Health}}{{.State.Health.Status}}{{end}}|"
               "{{.HostConfig.RestartPolicy.Name}}|{{.State.StartedAt}}|"
               "{{.Config.Image}}|{{.RestartCount}}")
    uso = {}
    for linea in ejecutar("docker", "stats", "--no-stream", "--format",
                          "{{.Name}}|{{.CPUPerc}}|{{.MemUsage}}").splitlines():
        nombre, cpu, memoria = linea.split("|")
        uso[nombre] = (cpu.strip(), memoria.split("/")[0].strip())
    problemas, todos = [], []
    for linea in ejecutar("docker", "inspect", "--format", formato, *ids).splitlines():
        nombre, estado, codigo, salud, politica, inicio, imagen, reinicios = linea.split("|")
        nombre = nombre.lstrip("/")
        cpu, memoria = uso.get(nombre, ("", ""))
        todos.append({"nombre": nombre, "estado": estado, "salud": salud,
                      "desde": inicio, "cpu": cpu, "memoria": memoria,
                      "imagen": imagen, "reinicios": int(reinicios or 0)})
        if estado == "restarting":
            problema = "se reinicia sin parar"
        elif estado == "running" and salud == "unhealthy":
            problema = "en marcha, pero unhealthy"
        elif estado != "running" and (politica in POLITICAS_SIEMPRE
                                      or (politica == "on-failure" and codigo != "0")):
            problema = f"parado ({estado}, código {codigo})"
        else:
            continue
        problemas.append({"nombre": nombre, "problema": problema})
    return problemas, todos


def actualizaciones():
    """Líneas ERROR del registro de los últimos días (con su hora)."""
    limite = datetime.datetime.now() - datetime.timedelta(days=DIAS_ACTUALIZACIONES)
    errores = []
    try:
        with open(LOG_ACTUALIZACIONES, errors="replace") as f:
            for linea in f:
                m = re.match(r"(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),\d+ ERROR (.*)", linea)
                if m and datetime.datetime.fromisoformat(m.group(1)) >= limite:
                    errores.append(f"{m.group(1)} {m.group(2).strip()[:200]}")
    except FileNotFoundError:
        pass
    return errores[-10:]


# ---------- Informe diario (--diario) ----------

def registro(*filtro):
    """Entradas del registro de las últimas 24 h, como diccionarios."""
    salida = ejecutar("journalctl", "--since=-24h", "-o", "json", "--no-pager", *filtro,
                      espera=120)
    entradas = []
    for linea in salida.splitlines():
        try:
            e = json.loads(linea)
        except ValueError:
            continue
        if isinstance(e.get("MESSAGE", ""), str):  # los binarios llegan como listas
            entradas.append(e)
    return entradas


def ssh():
    """Entradas (usuario, IP, método: veces) y conexiones fallidas por IP.

    Una conexión fallida deja varias líneas (Invalid user, Connection closed…):
    se cuentan conexiones distintas por IP y puerto de origen.
    """
    entradas, fallidas, aceptadas = {}, {}, set()
    for e in registro("-u", "ssh.service", "--output-fields=MESSAGE"):
        m = re.search(r"Accepted (\S+) for (\S+) from (\S+) port (\d+)", e["MESSAGE"])
        if m:
            clave = f"{m.group(2)}|{m.group(3)}|{m.group(1)}"
            entradas[clave] = entradas.get(clave, 0) + 1
            aceptadas.add((m.group(3), m.group(4)))
            continue
        m = re.search(r"(?:Failed \S+ for (?:invalid user )?\S+ from|Invalid user \S* from|"
                      r"(?:Connection closed by|Disconnected from) (?:authenticating|invalid) "
                      r"user \S*) (\S+) port (\d+)", e["MESSAGE"])
        if m:
            fallidas.setdefault(m.group(1), set()).add(m.group(2))
    return {"entradas": entradas,
            "fallidas": {ip: len(puertos - {p for i, p in aceptadas if i == ip})
                         for ip, puertos in fallidas.items()}}


def fail2ban_dia():
    """Bloqueos y desbloqueos de las últimas 24 h, del registro de Fail2ban."""
    limite = datetime.datetime.now() - datetime.timedelta(days=1)
    cuenta = {"bloqueos": [], "desbloqueos": 0}
    with open(LOG_FAIL2BAN, errors="replace") as f:
        for linea in f:
            m = re.match(r"(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),\d+ .*\] (Ban|Unban) (\S+)", linea)
            if m and datetime.datetime.fromisoformat(m.group(1)) >= limite:
                if m.group(2) == "Ban":
                    cuenta["bloqueos"].append(m.group(3))
                else:
                    cuenta["desbloqueos"] += 1
    return cuenta


def cortafuegos():
    """Paquetes que bloqueó UFW (LOGLEVEL=low), agrupados. Solo el arranque actual.

    Los de difusión (multicast y broadcast, como las consultas IGMP del router)
    son ruido normal de la red de casa: se cuentan aparte.
    """
    total, ruido, origenes, puertos = 0, 0, {}, {}
    for e in registro("-k", "--output-fields=MESSAGE"):
        if "UFW BLOCK" not in e["MESSAGE"]:
            continue
        campos = dict(c.split("=", 1) for c in e["MESSAGE"].split() if "=" in c)
        destino = campos.get("DST", "")
        try:
            difusion = ipaddress.ip_address(destino).is_multicast or destino.endswith(".255")
        except ValueError:
            difusion = False
        if difusion or campos.get("PROTO") == "2":  # 2 = IGMP
            ruido += 1
            continue
        total += 1
        origen = f"{campos.get('SRC', '?')}|{campos.get('IN', '?')}"
        origenes[origen] = origenes.get(origen, 0) + 1
        puerto = f"{campos.get('DPT', '-')}/{campos.get('PROTO', '?').lower()}"
        puertos[puerto] = puertos.get(puerto, 0) + 1
    mas = lambda d: sorted(d.items(), key=lambda x: -x[1])[:5]
    return {"total": total, "ruido": ruido, "origenes": mas(origenes), "puertos": mas(puertos)}


def errores():
    """Mensajes de error o peores (prioridad 0 a 3), por servicio."""
    por_origen = {}
    for e in registro("-p", "0..3",
                      "--output-fields=PRIORITY,_SYSTEMD_UNIT,_SYSTEMD_USER_UNIT,SYSLOG_IDENTIFIER"):
        origen = (e.get("_SYSTEMD_USER_UNIT") or e.get("_SYSTEMD_UNIT")
                  or e.get("SYSLOG_IDENTIFIER") or "?")
        prioridad = int(e.get("PRIORITY", 3))
        veces, peor = por_origen.get(origen, (0, 7))
        por_origen[origen] = (veces + 1, min(peor, prioridad))
    return sorted(([o, v, p] for o, (v, p) in por_origen.items()), key=lambda x: (x[2], -x[1]))


def arranques():
    """Arranques de las últimas 24 h y si el anterior se apagó bien.

    Un apagado ordenado deja al final de su registro las líneas de systemd al
    apagar; un corte de luz o un cuelgue, no. Si unattended-upgrades pidió el
    reinicio, lo dice su propio registro.
    """
    lista_ = json.loads(ejecutar("journalctl", "--list-boots", "-o", "json", "--no-pager"))
    lista_.sort(key=lambda b: b["first_entry"])
    ahora = time.time()
    try:
        with open(LOG_ACTUALIZACIONES, errors="replace") as f:
            reinicios_apt = [datetime.datetime.fromisoformat(m.group(1)).timestamp()
                             for m in (re.match(r"(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),\d+ .*reboot",
                                                l, re.I) for l in f) if m]
    except FileNotFoundError:
        reinicios_apt = []
    resultado = []
    for previo, b in zip(lista_, lista_[1:]):
        inicio = b["first_entry"] / 1e6
        if ahora - inicio > 86400:
            continue
        final = registro_de(previo["boot_id"])
        fin_previo = previo["last_entry"] / 1e6
        if not any(marca in m for m in final for marca in APAGADO):
            motivo = "inesperado"
        elif any(0 <= fin_previo - t < 1800 for t in reinicios_apt):
            motivo = "actualizaciones"
        else:
            motivo = "ordenado"
        resultado.append({"hora": int(inicio), "motivo": motivo})
    return resultado


def registro_de(arranque):
    salida = ejecutar("journalctl", "-b", arranque, "-n", "50", "-o", "cat", "--no-pager",
                      espera=60)
    return [l.strip() for l in salida.splitlines()]


def diario():
    datos = {"hora": int(time.time())}
    for clave, funcion in (("ssh", ssh), ("fail2ban", fail2ban_dia),
                           ("cortafuegos", cortafuegos), ("errores", errores),
                           ("arranques", arranques)):
        try:
            datos[clave] = funcion()
        except Exception as e:  # cada parte falla por separado
            datos[clave + "_error"] = f"{e.__class__.__name__}: {e}"[:200]
    guardar(datos, SALIDA_DIARIO)


def guardar(datos, ruta):
    temporal = ruta + ".tmp"
    with open(temporal, "w") as f:
        json.dump(datos, f, ensure_ascii=False, indent=1)
    os.chmod(temporal, 0o640)
    os.replace(temporal, ruta)


def main():
    if "--diario" in sys.argv:
        return diario()
    estado = {"hora": int(time.time())}
    for clave, funcion in (("fail2ban", fail2ban), ("contenedores", contenedores),
                           ("actualizaciones", actualizaciones)):
        try:
            estado[clave] = funcion()
        except Exception as e:  # cada comprobación falla por separado
            estado[clave + "_error"] = f"{e.__class__.__name__}: {e}"[:200]
    if "contenedores" in estado:
        estado["contenedores"], estado["todos_contenedores"] = estado["contenedores"]
    guardar(estado, SALIDA)


if __name__ == "__main__":
    main()
