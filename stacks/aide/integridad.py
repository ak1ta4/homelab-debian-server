#!/usr/bin/env python3
"""Homelab: integridad de archivos con AIDE (Fase 5.8).

Corre como root a las 8:30, después de apt. Compara /etc, /usr, /boot,
/opt/homelab y las claves de acceso de cada cuenta con la base de ayer, y la
renueva para que mañana solo salga lo nuevo (el informe deja constancia de
cada cambio y la base va en las copias de restic).

Cada archivo cambiado se clasifica:
- "actualizaciones": es de un paquete que dpkg tocó en las últimas 26 h, o lo
  generan los disparadores de apt (initramfs, cachés…) ese mismo día;
- "repositorio": un archivo de /opt/homelab igual que en su último commit, o
  un script, unidad o configuración del homelab idéntico a su original en
  /opt/homelab (lo instaló un instalador revisado);
- "criticos": claves SSH, TOTP, sudo, cuentas, SSH o PAM. Aviso grave;
- "otros": lo demás. Importante en el informe.

El resultado, solo con rutas (sin contenidos), va a
/var/lib/homelab-aide/resultado.json.
"""

import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import time

ESTADO = "/var/lib/homelab-aide"
CONF = "/etc/homelab/aide/aide.conf"
BASE = f"{ESTADO}/aide.db.gz"
NUEVA = f"{ESTADO}/aide.db.new.gz"
ANTERIOR = f"{ESTADO}/aide.db.anterior.gz"
RESULTADO = f"{ESTADO}/resultado.json"
VENTANA = 26 * 3600
CRITICOS = re.compile(r"(/authorized_keys2?$|/\.google_authenticator$|^/etc/sudoers"
                      r"|^/etc/(passwd|shadow|group|gshadow)$|^/etc/ssh/|^/etc/pam\.d/"
                      r"|^/etc/security/|^/root/\.ssh)")
# Lo que regeneran los disparadores de dpkg cuando se instala algo.
DISPARADORES = ("/boot/", "/etc/ld.so.cache", "/etc/alternatives/", "/usr/lib/modules/",
                "/usr/share/info/dir", "/usr/share/mime/", "/usr/share/icons/",
                "/usr/share/glib-2.0/schemas/", "/usr/share/applications/mimeinfo.cache",
                "/usr/lib/x86_64-linux-gnu/gdk-pixbuf", "/usr/lib/x86_64-linux-gnu/gio/",
                "/usr/lib/locale/", "/etc/ssl/certs/", "/usr/share/fonts/",
                "/etc/apparmor.d/cache", "/usr/share/man/", "/var/spool/cron/crontabs")
# Lo que instalan los instaladores del repositorio.
DEL_HOMELAB = ("/usr/local/lib/homelab-", "/etc/systemd/system/homelab-",
               "/etc/systemd/system/apt-daily-upgrade.", "/etc/homelab/")
REPO = "/opt/homelab"
MAX_RUTAS = 50


def aide(*orden):
    r = subprocess.run(["aide", "--config", CONF, *orden], capture_output=True, text=True,
                       timeout=2 * 3600)
    return r.returncode, r.stdout, r.stderr


def de_paquetes():
    """Archivos de los paquetes que dpkg instaló o actualizó en la ventana."""
    archivos, ahora = set(), time.time()
    for lista in glob.glob("/var/lib/dpkg/info/*.list"):
        if ahora - os.path.getmtime(lista) < VENTANA:
            with open(lista, errors="replace") as f:
                archivos.update(linea.rstrip("\n") for linea in f)
    return archivos


def huella(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for trozo in iter(lambda: f.read(1 << 20), b""):
            h.update(trozo)
    return h.hexdigest()


def del_repositorio():
    """Huellas de los archivos de /opt/homelab/stacks, para reconocer lo instalado."""
    huellas = set()
    for ruta in glob.glob("/opt/homelab/stacks/**/*", recursive=True):
        if os.path.isfile(ruta):
            try:
                huellas.add(huella(ruta))
            except OSError:
                pass
    return huellas


def del_homelab(ruta):
    """Un archivo que instalan los instaladores, o el enlace que deja
    `systemctl enable` apuntando a uno de ellos."""
    real = os.path.realpath(ruta)
    return os.path.isfile(real) and (ruta.startswith(DEL_HOMELAB) or (
        os.path.islink(ruta) and real.startswith(DEL_HOMELAB)))


def sin_confirmar():
    """Archivos de /opt/homelab que no coinciden con su último commit (cambiados
    a mano o sin commit). Lo que llega con git am coincide y no sale aquí.
    None si git falla: entonces todo cuenta como "otros"."""
    r = subprocess.run(["git", "--no-optional-locks", "-c", f"safe.directory={REPO}",
                        "-C", REPO, "status", "--porcelain", "-z", "--untracked-files=all"],
                       capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        return None
    return {f"{REPO}/{linea[3:]}" for linea in r.stdout.split("\0") if len(linea) > 3}


def solo_fechas(detalles):
    """Una carpeta que solo cambió de fecha (porque cambió algo dentro)."""
    return set(detalles) <= {"modify_time", "change_time"}


def clasificar(informe):
    paquetes = de_paquetes()
    hubo_apt = bool(paquetes)
    repositorio = None
    sucios = False  # sin calcular todavía
    cambios = {"actualizaciones": 0, "repositorio": 0, "criticos": [], "otros": []}
    for tipo in ("added", "removed", "changed"):
        for ruta, atributos in informe.get(tipo, {}).items():
            if tipo == "changed" and atributos.startswith("d") \
                    and solo_fechas(informe.get("details", {}).get(ruta, {})):
                continue
            etiqueta = {"added": "nuevo", "removed": "borrado", "changed": "cambiado"}[tipo]
            if CRITICOS.search(ruta):
                cambios["criticos"].append(f"{ruta} ({etiqueta})")
            elif ruta in paquetes or (hubo_apt and ruta.startswith(DISPARADORES)):
                cambios["actualizaciones"] += 1
            elif ruta.startswith(REPO + "/"):
                if sucios is False:
                    sucios = sin_confirmar()
                if sucios is not None and ruta not in sucios:
                    cambios["repositorio"] += 1
                else:
                    cambios["otros"].append(f"{ruta} ({etiqueta})")
            elif del_homelab(ruta):
                if repositorio is None:
                    repositorio = del_repositorio()
                if huella(os.path.realpath(ruta)) in repositorio:
                    cambios["repositorio"] += 1
                else:
                    cambios["otros"].append(f"{ruta} ({etiqueta})")
            else:
                cambios["otros"].append(f"{ruta} ({etiqueta})")
    cambios["n_otros"] = len(cambios["otros"])
    cambios["otros"] = sorted(cambios["otros"])[:MAX_RUTAS]
    return cambios


def guardar(resultado):
    with open(RESULTADO + ".tmp", "w") as f:
        json.dump(resultado, f, ensure_ascii=False, indent=1)
    os.chmod(RESULTADO + ".tmp", 0o644)
    os.replace(RESULTADO + ".tmp", RESULTADO)


def main():
    inicio = time.time()
    resultado = {"hora": inicio, "ok": True}
    if not os.path.exists(BASE):
        codigo, _, error = aide("--init")
        if codigo != 0 or not os.path.exists(NUEVA):
            resultado.update(ok=False, error=f"--init: código {codigo}: {error.strip()[-300:]}")
        else:
            os.replace(NUEVA, BASE)
            resultado["base_nueva"] = True
        resultado["duracion"] = round(time.time() - inicio)
        guardar(resultado)
        print(json.dumps(resultado, ensure_ascii=False))
        return 0 if resultado["ok"] else 1
    # --update compara y escribe la base nueva en una sola pasada. Códigos:
    # 0 sin cambios, 1-7 cambios (nuevos, borrados, cambiados), 14 o más, error.
    codigo, salida, error = aide("--update")
    if codigo >= 14 or not os.path.exists(NUEVA):
        resultado.update(ok=False, error=f"código {codigo}: {error.strip()[-300:]}")
    else:
        try:
            informe = json.loads(salida) if salida.strip() else {}
        except ValueError:
            informe = {}
            resultado.update(ok=False, error="el informe de AIDE no es JSON")
        resultado["total"] = informe.get("number_of_entries", {}).get("total")
        resultado["cambios"] = clasificar(informe)
        os.replace(BASE, ANTERIOR)
        os.replace(NUEVA, BASE)
    resultado["duracion"] = round(time.time() - inicio)
    guardar(resultado)
    print(json.dumps(resultado, ensure_ascii=False))
    return 0 if resultado["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
