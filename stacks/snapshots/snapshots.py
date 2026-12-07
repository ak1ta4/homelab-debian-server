#!/usr/bin/env python3
"""Homelab: snapshots del disco de datos con btrbk, cada hora.

Ejecuta btrbk con /etc/homelab/btrbk.conf y deja un resumen (cuántos hay de
cada subvolumen y el más reciente) en /var/lib/homelab-snapshots/resultado.json,
para /disco del bot y el informe, que no pueden leer /srv/datos/snapshots.
"""

import json
import os
import re
import subprocess
import sys
import time

CONF = "/etc/homelab/btrbk.conf"
CARPETA = "/srv/datos/snapshots"
ESTADO = "/var/lib/homelab-snapshots"
RESULTADO = f"{ESTADO}/resultado.json"


def main():
    if not os.path.ismount("/srv/datos"):
        print("El disco de datos no está montado: no hago nada")
        return 0
    r = subprocess.run(["btrbk", "-c", CONF, "-q", "run"], capture_output=True, text=True,
                       timeout=3600)
    resumen = {}
    for nombre in sorted(os.listdir(CARPETA)):
        m = re.fullmatch(r"(.+)\.(\d{8}T\d{4})(_\d+)?", nombre)
        if m:
            s = resumen.setdefault(m.group(1), {"n": 0, "ultimo": ""})
            s["n"] += 1
            s["ultimo"] = max(s["ultimo"], m.group(2))
    resultado = {"hora": time.time(), "ok": r.returncode == 0,
                 "error": (r.stderr or r.stdout).strip()[-300:] if r.returncode else "",
                 "subvolumenes": resumen}
    os.makedirs(ESTADO, exist_ok=True)
    with open(RESULTADO + ".tmp", "w") as f:
        json.dump(resultado, f, ensure_ascii=False, indent=1)
    os.chmod(RESULTADO + ".tmp", 0o644)
    os.replace(RESULTADO + ".tmp", RESULTADO)
    print(json.dumps(resultado, ensure_ascii=False))
    return r.returncode


if __name__ == "__main__":
    sys.exit(main())
