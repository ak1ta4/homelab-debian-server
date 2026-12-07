#!/usr/bin/env python3
"""Homelab: copias de seguridad locales con restic (Fase 6.1).

Corre como root a las 3:00, después del volcado de la base de datos que hace
Immich (2:00) y antes del actualizador (6:30). El portátil tiene dos discos y
cada uno guarda, cifrada, la copia de lo que vive en el otro:

- "datos" (en el nvme, /var/backups/restic): las fotos de Immich con sus
  volcados de la base de datos y los archivos del PC (disco de datos).
- "sistema" (en el disco de datos, /srv/datos/copias/restic): la configuración
  de los servicios y del sistema (nvme). Las SQLite de los servicios se vuelcan
  antes de forma coherente, sin pararlos.

Después de copiar, borra las copias viejas (7 diarias, 4 semanales y 12
mensuales) y los domingos comprueba una parte de los datos leyéndolos de
verdad. El resultado, sin secretos, va a /var/lib/homelab-copias/resultado.json:
lo leen el avisador, el informe y el bot. La clave de restic está en
/etc/homelab/copias/clave (root, 600) y nunca se muestra.

Uso: copias.py [--comprobar-todo]
"""

import fcntl
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time

ESTADO = "/var/lib/homelab-copias"
RESULTADO = f"{ESTADO}/resultado.json"
VOLCADOS = f"{ESTADO}/sqlite"
PAQUETES = f"{ESTADO}/paquetes"
CLAVE = "/etc/homelab/copias/clave"
GUARDAR = ["--keep-daily", "7", "--keep-weekly", "4", "--keep-monthly", "12"]
# Lo que no se copia del nvme: Postgres de Immich (sus volcados ya van en
# "datos"), cachés y las copias del actualizador (son copias de datos).
FUERA = ["/srv/datos", "/srv/immich/postgres", "/srv/jellyfin/cache",
         "/var/lib/homelab-actualizador/copias"]


def servicios():
    return sorted(f"/srv/{s}" for s in os.listdir("/srv")
                  if s != "datos" and os.path.isdir(f"/srv/{s}"))


REPOS = [
    {"nombre": "datos", "que": "fotos de Immich y archivos del PC",
     "repo": "/var/backups/restic",
     "rutas": lambda: ["/srv/datos/immich/library", "/srv/datos/immich/upload",
                       "/srv/datos/immich/profile", "/srv/datos/immich/backups",
                       "/srv/datos/archivos", "/srv/datos/fotos"],
     "excluir": []},
    {"nombre": "sistema", "que": "configuración de los servicios y del sistema",
     "repo": "/srv/datos/copias/restic",
     "rutas": lambda: servicios() + ["/etc", "/opt/homelab", "/usr/local/lib",
                                     "/var/lib/homelab-avisos", "/var/lib/homelab-actualizador",
                                     "/var/lib/homelab-aide",
                                     VOLCADOS, PAQUETES],
     "excluir": FUERA},
]


def restic(repo, *orden, espera=6 * 3600):
    entorno = dict(os.environ, RESTIC_PASSWORD_FILE=CLAVE)
    if "CACHE_DIRECTORY" in os.environ:
        entorno["RESTIC_CACHE_DIR"] = os.environ["CACHE_DIRECTORY"]
    return subprocess.run(["restic", "-r", repo, *orden], capture_output=True, text=True,
                          timeout=espera, env=entorno)


def error(r):
    """La última línea útil de un error de restic, sin rutas largas."""
    lineas = [l for l in (r.stderr or r.stdout).strip().splitlines() if l.strip()]
    return lineas[-1][:300] if lineas else f"código {r.returncode}"


def volcar_sqlite():
    """Copia coherente de cada SQLite de los servicios (API de copia de SQLite)."""
    shutil.rmtree(VOLCADOS, ignore_errors=True)
    hechos, errores = 0, []
    for raiz in servicios():
        for d, carpetas, archivos in os.walk(raiz):
            carpetas[:] = [c for c in carpetas if os.path.join(d, c) not in FUERA]
            for a in archivos:
                ruta = os.path.join(d, a)
                if a.endswith(("-wal", "-shm", "-journal")) or not os.path.isfile(ruta):
                    continue
                try:
                    with open(ruta, "rb") as f:
                        if f.read(16) != b"SQLite format 3\x00":
                            continue
                    destino = VOLCADOS + ruta
                    os.makedirs(os.path.dirname(destino), mode=0o700, exist_ok=True)
                    volcar(ruta, destino)
                    hechos += 1
                except (OSError, sqlite3.Error) as e:
                    errores.append(f"{ruta}: {e}")
    return hechos, errores


def volcar(ruta, destino):
    """Copia de SQLite en solo lectura. Si una base en WAL no se deja abrir así
    (su carpeta es de solo lectura para esta unidad), se copia antes con su
    -wal a una carpeta temporal y se vuelca desde ahí."""
    try:
        origen = sqlite3.connect(f"file:{ruta}?mode=ro", uri=True, timeout=60)
        origen.execute("select count(*) from sqlite_master")
    except sqlite3.OperationalError:
        temporal = tempfile.mkdtemp()
        for extra in ("", "-wal"):
            if os.path.exists(ruta + extra):
                shutil.copy2(ruta + extra, os.path.join(temporal, "base" + extra))
        origen = sqlite3.connect(os.path.join(temporal, "base"), timeout=60)
    else:
        temporal = None
    copia = sqlite3.connect(destino)
    try:
        with copia:
            origen.backup(copia)
    finally:
        origen.close()
        copia.close()
        if temporal:
            shutil.rmtree(temporal, ignore_errors=True)


def guardar_paquetes():
    os.makedirs(PAQUETES, mode=0o700, exist_ok=True)
    for nombre, orden in (("seleccion.txt", ["dpkg", "--get-selections"]),
                          ("manuales.txt", ["apt-mark", "showmanual"])):
        with open(f"{PAQUETES}/{nombre}", "w") as f:
            subprocess.run(orden, stdout=f, check=False)


def copiar(r, anterior, comprobar):
    """Copia, limpieza, tamaño y (si toca) comprobación de un repositorio."""
    res = {"nombre": r["nombre"], "que": r["que"], "repo": r["repo"], "ok": False, "aviso": "",
           "comprobado": anterior.get("comprobado"), "comprobacion": anterior.get("comprobacion")}
    inicio = time.time()
    rutas = [p for p in r["rutas"]() if os.path.exists(p)]
    restic(r["repo"], "unlock")  # cerrojos que dejó una copia interrumpida
    orden = ["backup", "--json", "--tag", "nocturna", "--exclude-caches"]
    for e in r["excluir"]:
        orden += ["--exclude", e]
    b = restic(r["repo"], *orden, *rutas)
    resumen = {}
    for linea in b.stdout.splitlines():
        try:
            m = json.loads(linea)
        except ValueError:
            continue
        if m.get("message_type") == "summary":
            resumen = m
    # 3: la copia se hizo, pero no se pudo leer algún archivo.
    if b.returncode not in (0, 3) or not resumen.get("snapshot_id"):
        res["error"] = "copia: " + error(b)
        res["duracion"] = round(time.time() - inicio)
        return res
    if b.returncode == 3:
        res["aviso"] = "no se pudo leer algún archivo: " + error(b)
    res.update(ok=True, instantanea=resumen["snapshot_id"][:8],
               archivos=resumen.get("total_files_processed", 0),
               copiado=resumen.get("total_bytes_processed", 0),
               nuevo=resumen.get("data_added", 0))
    f = restic(r["repo"], "forget", "--prune", "--tag", "nocturna", *GUARDAR)
    if f.returncode != 0:
        res["aviso"] = (res["aviso"] + "; " if res["aviso"] else "") + "limpieza: " + error(f)
    s = restic(r["repo"], "stats", "--mode", "raw-data", "--json")
    try:
        res["ocupa"] = json.loads(s.stdout)["total_size"]
    except (ValueError, KeyError):
        pass
    if comprobar:
        c = restic(r["repo"], "check", "--read-data" if comprobar == "todo"
                   else "--read-data-subset=10%")
        res["comprobado"] = time.time()
        res["comprobacion"] = ("bien (todos los datos)" if comprobar == "todo" else "bien (10 %)") \
            if c.returncode == 0 else "FALLA: " + error(c)
        if c.returncode != 0:
            res["ok"] = False
            res["error"] = "comprobación: " + error(c)
    res["duracion"] = round(time.time() - inicio)
    return res


def main():
    os.makedirs(ESTADO, exist_ok=True)
    cerrojo = open(f"{ESTADO}/.cerrojo", "w")
    try:
        fcntl.flock(cerrojo, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("Ya hay una copia en marcha.")
        return 1
    try:
        with open(RESULTADO) as f:
            previos = {r["nombre"]: r for r in json.load(f).get("repos", [])}
    except (OSError, ValueError, KeyError):
        previos = {}
    comprobar = "todo" if "--comprobar-todo" in sys.argv else \
        "parte" if time.localtime().tm_wday == 6 else None
    resultado = {"hora": time.time()}
    hechos, errores = volcar_sqlite()
    resultado["sqlite"] = hechos
    resultado["sqlite_errores"] = errores
    guardar_paquetes()
    resultado["repos"] = []
    for r in REPOS:
        try:
            res = copiar(r, previos.get(r["nombre"], {}), comprobar)
        except (OSError, subprocess.SubprocessError) as e:
            res = {"nombre": r["nombre"], "que": r["que"], "repo": r["repo"], "ok": False,
                   "error": f"{e.__class__.__name__}: {e}"[:300]}
        print(f"{r['nombre']}: " + ("bien" if res["ok"] else "FALLA") + " "
              + json.dumps({k: v for k, v in res.items() if k not in ("que", "repo")},
                           ensure_ascii=False))
        resultado["repos"].append(res)
    resultado["fin"] = time.time()
    with open(RESULTADO + ".tmp", "w") as f:
        json.dump(resultado, f, ensure_ascii=False, indent=1)
    os.chmod(RESULTADO + ".tmp", 0o644)
    os.replace(RESULTADO + ".tmp", RESULTADO)
    if errores:
        print("SQLite que no se pudieron volcar: " + "; ".join(errores))
    return 0 if all(r["ok"] for r in resultado["repos"]) else 1


if __name__ == "__main__":
    sys.exit(main())
