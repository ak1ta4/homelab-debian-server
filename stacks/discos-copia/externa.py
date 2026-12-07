#!/usr/bin/env python3
"""Homelab: copias a los discos de la base AISENS (Fase 6.3).

Corre como root a las 4:20, después de la copia de las 3:00, sin red. Cada
disco por separado y solo si está montado: con la base apagada no escribe nada
(en /mnt quedaría en el nvme) y lo anota como desconectado.

- hdd-copias (/mnt/hdd-copias/restic): "restic copy" de los dos repositorios
  de restic, "datos" y "sistema", con su historial. Misma clave que los
  originales (/etc/homelab/copias/clave). Después, la misma limpieza que los
  originales y, los domingos, una comprobación leyendo el 10 % de los datos.
- hdd-replica (/mnt/hdd-replica): réplica navegable de /srv/datos.
  - archivos y Videos, con btrbk y btrfs send/receive incremental desde los
    snapshots de cada hora (/etc/homelab/btrbk-replica.conf);
  - las fotos de Immich, que no son un subvolumen: rsync a
    /mnt/hdd-replica/immich/actual y un snapshot de solo lectura al día,
    guardando 14.

  externa.py           las copias (lo lanza el temporizador)
  externa.py --scrub   lee y comprueba las sumas de los tres discos btrfs
                       (el primer domingo de cada mes)

El resultado, sin secretos, va a /var/lib/homelab-externa/: lo leen el
avisador, el informe y el bot.
"""

import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
import time

ESTADO = "/var/lib/homelab-externa"
RESULTADO = f"{ESTADO}/resultado.json"
SCRUB = f"{ESTADO}/scrub.json"
CLAVE = "/etc/homelab/copias/clave"
GUARDAR = ["--keep-daily", "7", "--keep-weekly", "4", "--keep-monthly", "12"]
COPIAS = "/mnt/hdd-copias"
REPLICA = "/mnt/hdd-replica"
REPOS = [("datos", "/var/backups/restic"), ("sistema", "/srv/datos/copias/restic")]
BTRBK = "/etc/homelab/btrbk-replica.conf"
IMMICH = "/srv/datos/immich"
IMMICH_PARTES = ["library", "upload", "profile", "backups"]  # thumbs y encoded-video se regeneran
IMMICH_GUARDAR = 14
SCRUB_PUNTOS = ["/srv/datos", COPIAS, REPLICA]


def ejecutar(*orden, espera=6 * 3600, **kw):
    return subprocess.run(orden, capture_output=True, text=True, timeout=espera, **kw)


def ultima_linea(r):
    lineas = [l for l in (r.stderr or r.stdout).strip().splitlines() if l.strip()]
    return lineas[-1][:300] if lineas else f"código {r.returncode}"


def montado_btrfs(punto):
    r = ejecutar("findmnt", "-no", "FSTYPE", "--mountpoint", punto, espera=30)
    return r.returncode == 0 and r.stdout.strip() == "btrfs"


def uso(punto):
    s = os.statvfs(punto)
    total = s.f_blocks * s.f_frsize
    return {"total": total, "libre": s.f_bavail * s.f_frsize,
            "pc": round(100 * (total - s.f_bfree * s.f_frsize) / total, 1) if total else 0}


def restic(repo, *orden):
    entorno = dict(os.environ, RESTIC_PASSWORD_FILE=CLAVE, RESTIC_FROM_PASSWORD_FILE=CLAVE)
    if "CACHE_DIRECTORY" in os.environ:
        entorno["RESTIC_CACHE_DIR"] = os.environ["CACHE_DIRECTORY"]
    return ejecutar("restic", "-r", repo, *orden, env=entorno)


def copia_restic(nombre, origen, anterior, comprobar):
    destino = f"{COPIAS}/restic/{nombre}"
    res = {"nombre": nombre, "ok": False, "repo": destino,
           "comprobado": anterior.get("comprobado"), "comprobacion": anterior.get("comprobacion")}
    if not os.path.isfile(f"{destino}/config"):
        res["error"] = "el repositorio de la base no existe: repite instalar.sh"
        return res
    inicio = time.time()
    restic(destino, "unlock")
    c = restic(destino, "copy", "--from-repo", origen, "--tag", "nocturna")
    if c.returncode != 0:
        res["error"] = "copy: " + ultima_linea(c)
        return res
    f = restic(destino, "forget", "--prune", "--tag", "nocturna", *GUARDAR)
    if f.returncode != 0:
        res["aviso"] = "limpieza: " + ultima_linea(f)
    s = restic(destino, "snapshots", "--json", "--tag", "nocturna")
    try:
        instantaneas = json.loads(s.stdout)
        res["instantaneas"] = len(instantaneas)
        res["ultima"] = max(i["time"] for i in instantaneas)[:19] if instantaneas else None
    except (ValueError, KeyError):
        pass
    o = restic(origen, "snapshots", "--json", "--tag", "nocturna", "--latest", "1", "--no-lock")
    try:
        res["ultima_origen"] = max(i["time"] for i in json.loads(o.stdout))[:19]
    except (ValueError, KeyError):
        pass
    st = restic(destino, "stats", "--mode", "raw-data", "--json")
    try:
        res["ocupa"] = json.loads(st.stdout)["total_size"]
    except (ValueError, KeyError):
        pass
    res["ok"] = True
    if res.get("ultima_origen") and res.get("ultima") != res["ultima_origen"]:
        res["ok"] = False
        res["error"] = "la última copia del original no ha llegado a la base"
    if comprobar:
        k = restic(destino, "check", "--read-data-subset=10%")
        res["comprobado"] = time.time()
        res["comprobacion"] = "bien (10 %)" if k.returncode == 0 else "FALLA: " + ultima_linea(k)
        if k.returncode != 0:
            res["ok"] = False
            res["error"] = "comprobación: " + ultima_linea(k)
    res["duracion"] = round(time.time() - inicio)
    return res


def parte_copias(previo, comprobar):
    if not montado_btrfs(COPIAS):
        return {"conectado": False, "ok": False, "repos": previo.get("repos", [])}
    anteriores = {r["nombre"]: r for r in previo.get("repos", [])}
    repos = []
    for nombre, origen in REPOS:
        try:
            repos.append(copia_restic(nombre, origen, anteriores.get(nombre, {}), comprobar))
        except (OSError, subprocess.SubprocessError) as e:
            repos.append({"nombre": nombre, "ok": False, "error": f"{e.__class__.__name__}: {e}"[:300]})
    return {"conectado": True, "ok": all(r["ok"] for r in repos), "repos": repos, "uso": uso(COPIAS)}


def replica_btrbk():
    r = ejecutar("btrbk", "-c", BTRBK, "-q", "resume", "--preserve-snapshots")
    lista = {}
    for nombre in sorted(os.listdir(f"{REPLICA}/btrbk")):
        m = re.fullmatch(r"(.+)\.(\d{8}T\d{4})(_\d+)?", nombre)
        if m:
            s = lista.setdefault(m.group(1), {"n": 0, "ultimo": ""})
            s["n"] += 1
            s["ultimo"] = max(s["ultimo"], m.group(2))
    return r, lista


def replica_immich():
    """rsync de las fotos de Immich a un subvolumen y un snapshot al día."""
    base = f"{REPLICA}/immich"
    actual = f"{base}/actual"
    os.makedirs(base, mode=0o700, exist_ok=True)
    if not os.path.isdir(actual):
        ejecutar("btrfs", "subvolume", "create", actual, espera=60).check_returncode()
    partes = [f"{IMMICH}/{p}" for p in IMMICH_PARTES if os.path.isdir(f"{IMMICH}/{p}")]
    r = ejecutar("rsync", "-aHAX", "--numeric-ids", "--delete", "--delete-excluded", *partes, actual + "/")
    # 24: archivos que desaparecieron mientras se copiaban (Immich en marcha).
    if r.returncode not in (0, 24):
        return {"ok": False, "error": "rsync: " + ultima_linea(r)}
    hoy = time.strftime("%Y%m%d")
    snap = f"{base}/immich.{hoy}"
    if os.path.exists(snap):
        ejecutar("btrfs", "subvolume", "delete", snap, espera=600).check_returncode()
    ejecutar("btrfs", "subvolume", "snapshot", "-r", actual, snap, espera=600).check_returncode()
    snaps = sorted(n for n in os.listdir(base) if re.fullmatch(r"immich\.\d{8}", n))
    for viejo in snaps[:-IMMICH_GUARDAR]:
        ejecutar("btrfs", "subvolume", "delete", f"{base}/{viejo}", espera=600).check_returncode()
    snaps = snaps[-IMMICH_GUARDAR:]
    return {"ok": True, "n": len(snaps), "ultimo": hoy}


def parte_replica():
    if not montado_btrfs(REPLICA):
        return {"conectado": False, "ok": False}
    res = {"conectado": True, "ok": True, "errores": []}
    try:
        b, lista = replica_btrbk()
        res["subvolumenes"] = lista
        if b.returncode != 0:
            res["errores"].append("btrbk: " + ultima_linea(b))
    except (OSError, subprocess.SubprocessError) as e:
        res["errores"].append(f"btrbk: {e.__class__.__name__}: {e}"[:300])
    try:
        res["immich"] = replica_immich()
        if not res["immich"]["ok"]:
            res["errores"].append(res["immich"]["error"])
    except (OSError, subprocess.SubprocessError) as e:
        res["errores"].append(f"Immich: {e.__class__.__name__}: {e}"[:300])
    res["ok"] = not res["errores"]
    res["uso"] = uso(REPLICA)
    return res


def guardar(ruta, datos):
    with open(ruta + ".tmp", "w") as f:
        json.dump(datos, f, ensure_ascii=False, indent=1)
    os.chmod(ruta + ".tmp", 0o644)
    os.replace(ruta + ".tmp", ruta)


def leer(ruta):
    try:
        with open(ruta) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def copiar():
    previo = leer(RESULTADO)
    comprobar = time.localtime().tm_wday == 6
    resultado = {"hora": time.time()}
    resultado["copias"] = parte_copias(previo.get("copias", {}), comprobar)
    resultado["replica"] = parte_replica()
    ultimo_ok = previo.get("ultimo_ok", {})
    for parte in ("copias", "replica"):
        if resultado[parte]["ok"]:
            ultimo_ok[parte] = resultado["hora"]
    resultado["ultimo_ok"] = ultimo_ok
    resultado["fin"] = time.time()
    guardar(RESULTADO, resultado)
    print(json.dumps(resultado, ensure_ascii=False))
    conectados = [resultado[p] for p in ("copias", "replica") if resultado[p]["conectado"]]
    return 0 if all(p["ok"] for p in conectados) else 1


def scrub():
    resultado = {"hora": time.time(), "discos": []}
    for punto in SCRUB_PUNTOS:
        d = {"punto": punto}
        if not montado_btrfs(punto):
            d.update(conectado=False)
        else:
            inicio = time.time()
            r = ejecutar("btrfs", "scrub", "start", "-B", punto, espera=12 * 3600)
            texto = r.stdout + r.stderr
            sin_errores = "no errors found" in texto
            d.update(conectado=True, ok=r.returncode == 0 and sin_errores,
                     duracion=round(time.time() - inicio))
            m = re.search(r"Error summary:\s*(.*)", texto)
            d["resumen"] = (m.group(1).strip() if m else ultima_linea(r))[:300]
        resultado["discos"].append(d)
    resultado["fin"] = time.time()
    guardar(SCRUB, resultado)
    print(json.dumps(resultado, ensure_ascii=False))
    return 0 if all(d.get("ok", True) for d in resultado["discos"]) else 1


def main():
    os.makedirs(ESTADO, exist_ok=True)
    if not shutil.which("btrbk") or not shutil.which("rsync"):
        print("Falta btrbk o rsync: repite instalar.sh")
        return 1
    cerrojo = open(f"{ESTADO}/.cerrojo", "w")
    try:
        fcntl.flock(cerrojo, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("Ya hay otra pasada en marcha.")
        return 1
    return scrub() if "--scrub" in sys.argv else copiar()


if __name__ == "__main__":
    sys.exit(main())
