#!/usr/bin/python3 -I
"""Homelab: recoge lo que solo root puede leer para los avisos (Fase 5.2, D).

Corre como root, sin red (PrivateNetwork=yes) y sin el token de Telegram.
Escribe en /run/homelab-avisos/estado.json solo hechos sin secretos: IPs
bloqueadas por Fail2ban, contenedores (nombre, estado, salud, CPU y RAM) y
líneas de error de las actualizaciones automáticas. El avisador y el bot,
sin privilegios, lo leen.
"""
import datetime
import json
import os
import re
import subprocess
import time

SALIDA = "/run/homelab-avisos/estado.json"
LOG_ACTUALIZACIONES = "/var/log/unattended-upgrades/unattended-upgrades.log"
DIAS_ACTUALIZACIONES = 2
POLITICAS_SIEMPRE = {"always", "unless-stopped"}


def ejecutar(*orden):
    r = subprocess.run(orden, capture_output=True, text=True, timeout=30)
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
               "{{.HostConfig.RestartPolicy.Name}}|{{.State.StartedAt}}")
    uso = {}
    for linea in ejecutar("docker", "stats", "--no-stream", "--format",
                          "{{.Name}}|{{.CPUPerc}}|{{.MemUsage}}").splitlines():
        nombre, cpu, memoria = linea.split("|")
        uso[nombre] = (cpu.strip(), memoria.split("/")[0].strip())
    problemas, todos = [], []
    for linea in ejecutar("docker", "inspect", "--format", formato, *ids).splitlines():
        nombre, estado, codigo, salud, politica, inicio = linea.split("|")
        nombre = nombre.lstrip("/")
        cpu, memoria = uso.get(nombre, ("", ""))
        todos.append({"nombre": nombre, "estado": estado, "salud": salud,
                      "desde": inicio, "cpu": cpu, "memoria": memoria})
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


def main():
    estado = {"hora": int(time.time())}
    for clave, funcion in (("fail2ban", fail2ban), ("contenedores", contenedores),
                           ("actualizaciones", actualizaciones)):
        try:
            estado[clave] = funcion()
        except Exception as e:  # cada comprobación falla por separado
            estado[clave + "_error"] = f"{e.__class__.__name__}: {e}"[:200]
    if "contenedores" in estado:
        estado["contenedores"], estado["todos_contenedores"] = estado["contenedores"]
    temporal = SALIDA + ".tmp"
    with open(temporal, "w") as f:
        json.dump(estado, f, ensure_ascii=False, indent=1)
    os.chmod(temporal, 0o640)
    os.replace(temporal, SALIDA)


if __name__ == "__main__":
    main()
